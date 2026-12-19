"""Executable research and math tools for Hansida (arXiv, OpenAlex, Wikipedia, safe math)."""

from __future__ import annotations

import ast
import asyncio
import math
import operator
import urllib.parse
import xml.etree.ElementTree as ET

import requests

_HTTP_TIMEOUT = 10
_UA = {"User-Agent": "HansidaStudyBot/2.0 (mailto:raj00.mkv@gmail.com)"}

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCS = {
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "abs": abs,
    "round": round,
    "comb": math.comb,
    "perm": math.perm,
    "factorial": math.factorial,
}

_SAFE_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def safe_calculate(expr: str) -> str | None:
    """Safely evaluate a mathematical expression using AST whitelisting."""
    cleaned = expr.strip().replace("^", "**")
    if not cleaned or len(cleaned) > 160:
        return None
    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _eval_node(tree.body)
        if isinstance(val, float):
            return f"{val:.6g}" if abs(val) >= 1e-4 or val == 0 else f"{val:.4e}"
        return str(val)
    except Exception:
        return None


def _eval_node(node: ast.AST):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return _SAFE_CONSTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large")
        return _SAFE_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_eval_node(a) for a in node.args]
        return _SAFE_FUNCS[node.func.id](*args)
    raise ValueError("Unsupported expression")


def parse_arxiv_xml(xml_text: str) -> list[dict]:
    """Parse arXiv Atom XML into concise paper metadata dicts."""
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml_text)
    papers: list[dict] = []
    for entry in root.findall("atom:entry", ns):
        title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
        summary = " ".join((entry.findtext("atom:summary", "", ns) or "").split())
        link = (entry.findtext("atom:id", "", ns) or "").strip()
        published = (entry.findtext("atom:published", "", ns) or "")[:4]
        authors = [
            a.findtext("atom:name", "", ns)
            for a in entry.findall("atom:author", ns)[:3]
        ]
        if title and link:
            papers.append(
                {
                    "title": title,
                    "year": published or "?",
                    "authors": ", ".join(a for a in authors if a),
                    "url": link,
                    "summary": summary[:380],
                    "source": "arXiv",
                }
            )
    return papers


def search_arxiv(query: str, max_results: int = 3) -> list[dict]:
    try:
        q = urllib.parse.quote(query)
        url = (
            f"https://export.arxiv.org/api/query?search_query=all:{q}"
            f"&start=0&max_results={max_results}&sortBy=relevance"
        )
        resp = requests.get(url, headers=_UA, timeout=_HTTP_TIMEOUT)
        resp.raise_for_status()
        return parse_arxiv_xml(resp.text)
    except Exception as e:
        print(f"[TOOLS] arXiv search error: {e}")
        return []


def search_openalex(query: str, max_results: int = 3) -> list[dict]:
    try:
        params = {
            "search": query,
            "per-page": max_results,
            "sort": "cited_by_count:desc",
            "select": "id,title,publication_year,cited_by_count,doi,primary_location,authorships",
        }
        resp = requests.get("https://api.openalex.org/works", params=params, headers=_UA, timeout=_HTTP_TIMEOUT)
        resp.raise_for_status()
        results = []
        for w in resp.json().get("results", []):
            title = (w.get("title") or "").strip()
            if not title:
                continue
            authors = [
                (a.get("author") or {}).get("display_name", "")
                for a in (w.get("authorships") or [])[:3]
            ]
            url = w.get("doi") or (w.get("primary_location") or {}).get("landing_page_url") or w.get("id", "")
            results.append(
                {
                    "title": title,
                    "year": str(w.get("publication_year") or "?"),
                    "authors": ", ".join(a for a in authors if a),
                    "citations": w.get("cited_by_count", 0),
                    "url": url,
                    "source": "OpenAlex",
                }
            )
        return results
    except Exception as e:
        print(f"[TOOLS] OpenAlex search error: {e}")
        return []


def search_wikipedia(query: str) -> dict | None:
    try:
        slug = urllib.parse.quote(query.strip().replace(" ", "_"))
        resp = requests.get(
            f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}",
            headers=_UA,
            timeout=_HTTP_TIMEOUT,
        )
        if resp.status_code != 200:
            return None
        data = resp.json()
        extract = (data.get("extract") or "").strip()
        if not extract:
            return None
        return {
            "title": data.get("title", query),
            "extract": extract[:600],
            "url": (data.get("content_urls") or {}).get("desktop", {}).get("page", ""),
        }
    except Exception:
        return None


def gather_research(query: str) -> dict:
    """Gather grounded academic results from OpenAlex, arXiv, and Wikipedia."""
    return {
        "query": query,
        "openalex": search_openalex(query, max_results=3),
        "arxiv": search_arxiv(query, max_results=3),
        "wiki": search_wikipedia(query),
    }


async def gather_research_async(query: str) -> dict:
    return await asyncio.to_thread(gather_research, query)
