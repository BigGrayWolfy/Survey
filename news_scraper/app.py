"""
Flask 网页 UI — 输入关键词、企业词、日期范围，触发后台检索，
表格展示结果并支持 CSV / JSON / Markdown 导出。

启动:  python app.py   (默认 http://127.0.0.1:5000)
"""
import io
import csv
import json
import uuid
import logging
import threading
from datetime import date, timedelta

from flask import (Flask, render_template, request, jsonify, send_file,
                   redirect, url_for, abort)

from scraper import run_search, SearchConfig

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s | %(message)s")

app = Flask(__name__)

# 内存任务表 —— 单进程小工具够用，重启即清空
JOBS = {}
JOBS_LOCK = threading.Lock()

DEFAULT_KEYWORDS = ["团委书记", "支部书记", "团支书"]
DEFAULT_ENTERPRISE = [
    "企业", "公司", "集团", "国企", "央企", "民企",
    "厂", "车间", "项目部", "分公司", "子公司", "事业部",
]


def _parse_date(s, fallback):
    try:
        y, m, d = s.split("-")
        return date(int(y), int(m), int(d))
    except Exception:
        return fallback


def _job_progress(job_id):
    def cb(stage, cur, total, msg):
        with JOBS_LOCK:
            j = JOBS.get(job_id)
            if j:
                j["progress"] = {"stage": stage, "current": cur,
                                 "total": total, "msg": msg}
    return cb


def _run_job(job_id, cfg):
    try:
        articles = run_search(cfg, progress=_job_progress(job_id))
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["articles"] = [a.to_dict() for a in articles]
    except Exception as e:
        logging.exception("job failed")
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = str(e)


@app.get("/")
def index():
    today = date.today()
    return render_template(
        "index.html",
        default_keywords="，".join(DEFAULT_KEYWORDS),
        default_enterprise="，".join(DEFAULT_ENTERPRISE),
        default_start=(today - timedelta(days=365 * 3)).isoformat(),
        default_end=today.isoformat(),
    )


@app.post("/api/search")
def api_search():
    data = request.get_json(force=True, silent=True) or {}

    def _split(s):
        if not s:
            return []
        return [x.strip() for x in
                s.replace("，", ",").replace("、", ",").split(",") if x.strip()]

    keywords = _split(data.get("keywords")) or DEFAULT_KEYWORDS
    enterprise = _split(data.get("enterprise"))
    today = date.today()
    start = _parse_date(data.get("start"), today - timedelta(days=365 * 3))
    end = _parse_date(data.get("end"), today)
    engines = tuple(data.get("engines") or ("youth_search", "baidu", "bing"))
    max_pages = int(data.get("max_pages") or 5)
    require_enterprise = bool(data.get("require_enterprise"))

    cfg = SearchConfig(
        keywords=keywords,
        enterprise_keywords=enterprise,
        start_date=start,
        end_date=end,
        max_pages_per_engine=max_pages,
        engines=engines,
        require_enterprise=require_enterprise,
    )

    job_id = uuid.uuid4().hex
    with JOBS_LOCK:
        JOBS[job_id] = {"status": "running", "progress": {}, "articles": [],
                        "cfg": {
                            "keywords": keywords, "enterprise": enterprise,
                            "start": start.isoformat(), "end": end.isoformat(),
                            "engines": list(engines), "max_pages": max_pages,
                            "require_enterprise": require_enterprise,
                        }}
    t = threading.Thread(target=_run_job, args=(job_id, cfg), daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.get("/api/jobs/<job_id>")
def api_job(job_id):
    with JOBS_LOCK:
        j = JOBS.get(job_id)
        if not j:
            return jsonify({"error": "not_found"}), 404
        return jsonify(j)


@app.get("/api/jobs/<job_id>/export.<fmt>")
def api_export(job_id, fmt):
    with JOBS_LOCK:
        j = JOBS.get(job_id)
        if not j or j.get("status") != "done":
            abort(404)
        articles = j["articles"]

    if fmt == "json":
        buf = io.BytesIO(json.dumps(articles, ensure_ascii=False, indent=2).encode("utf-8"))
        return send_file(buf, mimetype="application/json",
                         as_attachment=True, download_name=f"news-{job_id[:8]}.json")

    if fmt == "csv":
        sio = io.StringIO()
        w = csv.writer(sio)
        w.writerow(["title", "source", "publish_date", "score",
                    "keywords_hit", "enterprise_hit", "engine", "url", "snippet"])
        for a in articles:
            w.writerow([a["title"], a["source"], a["publish_date"], a["score"],
                        "/".join(a["keywords_hit"]),
                        "/".join(a["enterprise_hit"]),
                        a["engine"], a["url"], a["snippet"]])
        # UTF-8 BOM 让 Excel 正确识别中文
        buf = io.BytesIO(("﻿" + sio.getvalue()).encode("utf-8"))
        return send_file(buf, mimetype="text/csv",
                         as_attachment=True, download_name=f"news-{job_id[:8]}.csv")

    if fmt in ("md", "markdown"):
        lines = ["| # | 标题 | 来源 | 日期 | 分 | 命中 | 链接 |",
                 "|---|------|------|------|----|------|------|"]
        for i, a in enumerate(articles, 1):
            title = a["title"].replace("|", "/")
            tags = "/".join(a["keywords_hit"] + a["enterprise_hit"])
            lines.append(f"| {i} | {title} | {a['source']} | "
                         f"{a['publish_date']} | {a['score']} | {tags} | "
                         f"[link]({a['url']}) |")
        buf = io.BytesIO("\n".join(lines).encode("utf-8"))
        return send_file(buf, mimetype="text/markdown",
                         as_attachment=True, download_name=f"news-{job_id[:8]}.md")

    abort(400)


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5000)
    p.add_argument("--debug", action="store_true")
    args = p.parse_args()
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
