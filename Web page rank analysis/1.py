from html import escape
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


HOST = "127.0.0.1"
PORT = 8000
PAGE_COUNT = 5
USER_AGENT = "Mozilla/5.0 (compatible; LinkAnalysisBot/1.0)"


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return

        for name, value in attrs:
            if name.lower() == "href" and value:
                self.links.append(value.strip())


def normalize_input_url(url):
    cleaned = url.strip()
    if not cleaned:
        return ""
    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"
    return cleaned


def canonicalize_url(url):
    parts = urlsplit(url)
    scheme = (parts.scheme or "https").lower()
    netloc = parts.netloc.lower()
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    if netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]

    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    return urlunsplit((scheme, netloc, path, "", ""))


def host_variants(url):
    canonical = canonicalize_url(url)
    parts = urlsplit(canonical)
    host = parts.netloc
    variants = {canonical}

    if host.startswith("www."):
        alt_host = host[4:]
    else:
        alt_host = f"www.{host}"

    variants.add(urlunsplit((parts.scheme, alt_host, parts.path, "", "")))
    return variants


def fetch_html(url, timeout=10):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        content_type = response.headers.get("Content-Type", "")
        charset = response.headers.get_content_charset() or "utf-8"
        body = response.read().decode(charset, errors="replace")
    return body, content_type


def extract_links(base_url, html):
    parser = LinkParser()
    parser.feed(html)

    resolved_links = []
    for raw_link in parser.links:
        lower = raw_link.lower()
        if lower.startswith(("javascript:", "mailto:", "tel:")):
            continue

        absolute = urljoin(base_url, raw_link)
        if absolute.startswith(("http://", "https://")):
            resolved_links.append(canonicalize_url(absolute))
    return resolved_links


def build_graph(urls):
    aliases = {}
    for original in urls:
        for variant in host_variants(original):
            aliases[variant] = original

    graph = {url: set() for url in urls}
    page_reports = []
    errors = []

    for url in urls:
        try:
            html, content_type = fetch_html(url)
            links = extract_links(url, html)
            matched_targets = sorted(
                {aliases[link] for link in links if link in aliases and aliases[link] != url}
            )

            graph[url].update(matched_targets)
            page_reports.append(
                {
                    "url": url,
                    "content_type": content_type or "Unknown",
                    "total_links_found": len(links),
                    "matched_targets": matched_targets,
                    "status": "Fetched successfully",
                }
            )
        except HTTPError as exc:
            errors.append(f"{url}: HTTP {exc.code}")
            page_reports.append(
                {
                    "url": url,
                    "content_type": "Unknown",
                    "total_links_found": 0,
                    "matched_targets": [],
                    "status": f"HTTP error {exc.code}",
                }
            )
        except URLError as exc:
            errors.append(f"{url}: {exc.reason}")
            page_reports.append(
                {
                    "url": url,
                    "content_type": "Unknown",
                    "total_links_found": 0,
                    "matched_targets": [],
                    "status": f"Network error: {exc.reason}",
                }
            )
        except Exception as exc:
            errors.append(f"{url}: {exc}")
            page_reports.append(
                {
                    "url": url,
                    "content_type": "Unknown",
                    "total_links_found": 0,
                    "matched_targets": [],
                    "status": f"Error: {exc}",
                }
            )

    return graph, page_reports, errors


def compute_pagerank(graph, damping=0.85, iterations=100, tolerance=1e-8):
    pages = list(graph)
    total_pages = len(pages)
    if total_pages == 0:
        return {}

    rank = {page: 1.0 / total_pages for page in pages}

    for _ in range(iterations):
        updated = {page: (1.0 - damping) / total_pages for page in pages}
        dangling_sum = sum(rank[page] for page, links in graph.items() if not links)

        for page, links in graph.items():
            if not links:
                continue
            share = rank[page] / len(links)
            for target in links:
                updated[target] += damping * share

        dangling_share = damping * dangling_sum / total_pages
        for page in pages:
            updated[page] += dangling_share

        delta = sum(abs(updated[page] - rank[page]) for page in pages)
        rank = updated
        if delta < tolerance:
            break

    return rank


def render_form(urls=None, error_message=""):
    urls = urls or [""] * PAGE_COUNT
    fields = []

    for index in range(PAGE_COUNT):
        value = escape(urls[index]) if index < len(urls) else ""
        fields.append(
            f"""
            <label for="url{index + 1}">Website URL {index + 1}</label>
            <input id="url{index + 1}" name="url{index + 1}" type="text" value="{value}" placeholder="https://example.com" required>
            """
        )

    error_html = (
        f'<div class="alert error">{escape(error_message)}</div>' if error_message else ""
    )

    return f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Website Link Analysis</title>
        <style>
            :root {{
                --bg: #f6f1e8;
                --panel: #fffdf9;
                --ink: #1f2933;
                --accent: #a63d40;
                --accent-soft: #f7d6bf;
                --line: #d8c8b5;
            }}
            * {{ box-sizing: border-box; }}
            body {{
                margin: 0;
                font-family: Georgia, "Times New Roman", serif;
                background:
                    radial-gradient(circle at top left, #f4d7c6 0, transparent 28%),
                    linear-gradient(135deg, #f8f4ec, #efe4d4);
                color: var(--ink);
            }}
            .wrap {{
                max-width: 960px;
                margin: 0 auto;
                padding: 32px 20px 48px;
            }}
            .hero {{
                background: var(--panel);
                border: 1px solid var(--line);
                border-radius: 20px;
                padding: 28px;
                box-shadow: 0 18px 45px rgba(86, 56, 31, 0.08);
            }}
            h1 {{
                margin-top: 0;
                font-size: clamp(2rem, 4vw, 3.4rem);
                line-height: 1.05;
            }}
            p {{
                line-height: 1.6;
            }}
            form {{
                display: grid;
                gap: 14px;
                margin-top: 24px;
            }}
            label {{
                display: block;
                margin-bottom: 6px;
                font-weight: 700;
            }}
            input {{
                width: 100%;
                padding: 14px 16px;
                border: 1px solid var(--line);
                border-radius: 12px;
                font-size: 1rem;
                background: #fff;
            }}
            button {{
                margin-top: 8px;
                padding: 14px 18px;
                border: 0;
                border-radius: 999px;
                font-size: 1rem;
                font-weight: 700;
                color: white;
                background: linear-gradient(135deg, #a63d40, #d45d39);
                cursor: pointer;
            }}
            .alert {{
                border-radius: 12px;
                padding: 14px 16px;
                margin-top: 18px;
            }}
            .error {{
                background: #fdecec;
                border: 1px solid #efb0b0;
                color: #7e1e1e;
            }}
            .tip {{
                margin-top: 20px;
                padding: 14px 16px;
                border-left: 4px solid var(--accent);
                background: var(--accent-soft);
                border-radius: 12px;
            }}
        </style>
    </head>
    <body>
        <div class="wrap">
            <section class="hero">
                <h1>Website Link Analysis</h1>
                <p>Enter exactly 5 real website URLs. The app fetches each page, extracts outgoing links, builds a directed graph between the submitted sites, and ranks them using PageRank.</p>
                {error_html}
                <form method="post">
                    {''.join(fields)}
                    <button type="submit">Analyze Websites</button>
                </form>
                <div class="tip">
                    Use full homepages or specific pages that are likely to link to one another. If two submitted websites never link to each other, their scores will still be computed but the graph will be sparse.
                </div>
            </section>
        </div>
    </body>
    </html>
    """


def render_results(urls, graph, page_reports, pagerank, errors):
    ranked_pages = sorted(pagerank.items(), key=lambda item: item[1], reverse=True)

    # Convert graph to JS format
    nodes = []
    edges = []

    for url in urls:
        nodes.append(f'{{id: "{url}", label: "{url}"}}')

    for source, targets in graph.items():
        for target in targets:
            edges.append(f'{{from: "{source}", to: "{target}"}}')

    return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>Link Analysis Results</title>

<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>

<style>
body {{
    margin: 0;
    font-family: Arial, sans-serif;
    background: #f4f6f9;
}}

.container {{
    max-width: 1200px;
    margin: auto;
    padding: 20px;
}}

.card {{
    background: white;
    padding: 20px;
    margin-bottom: 20px;
    border-radius: 10px;
    box-shadow: 0 4px 10px rgba(0,0,0,0.1);
    overflow-x: auto;
}}

h1, h2 {{
    margin-top: 0;
}}

table {{
    width: 100%;
    border-collapse: collapse;
}}

th, td {{
    padding: 10px;
    border: 1px solid #ddd;
    word-break: break-all;
}}

th {{
    background: #007bff;
    color: white;
}}

#network {{
    width: 100%;
    height: 500px;
    border: 1px solid #ccc;
    border-radius: 10px;
}}

.badge {{
    padding: 6px 10px;
    border-radius: 6px;
    background: #28a745;
    color: white;
    font-size: 14px;
}}

.error {{
    color: red;
}}
</style>
</head>

<body>

<div class="container">

<div class="card">
<h1>🔗 Link Analysis Results</h1>
<p>Total Websites: <span class="badge">{len(urls)}</span></p>
</div>

<div class="card">
<h2>📊 PageRank Results</h2>
<table>
<tr>
<th>Rank</th>
<th>Website</th>
<th>Score</th>
</tr>
"""

    # Ranking Table
    for i, (url, score) in enumerate(ranked_pages, 1):
        html_row = f"""
<tr>
<td>{i}</td>
<td>{url}</td>
<td>{round(score, 6)}</td>
</tr>
"""
        return_html = html_row
        yield_html = html_row  # placeholder (avoid lint confusion)

    table_rows = "".join(
        f"<tr><td>{i}</td><td>{url}</td><td>{round(score,6)}</td></tr>"
        for i, (url, score) in enumerate(ranked_pages, 1)
    )

    html_end = f"""
{table_rows}
</table>
</div>

<div class="card">
<h2>🌐 Link Graph Visualization</h2>
<div id="network"></div>
</div>

<div class="card">
<h2>📄 Crawl Report</h2>
"""

    reports_html = ""
    for report in page_reports:
        reports_html += f"""
<p><b>{report["url"]}</b><br>
Status: {report["status"]}<br>
Links Found: {report["total_links_found"]}<br>
Matched: {", ".join(report["matched_targets"]) if report["matched_targets"] else "None"}
</p><hr>
"""

    error_html = ""
    if errors:
        error_html = "<div class='card'><h2>Errors</h2>"
        for e in errors:
            error_html += f"<p class='error'>{e}</p>"
        error_html += "</div>"

    script = f"""
<script>
var nodes = new vis.DataSet([{",".join(nodes)}]);
var edges = new vis.DataSet([{",".join(edges)}]);

var container = document.getElementById('network');
var data = {{ nodes: nodes, edges: edges }};
var options = {{
    nodes: {{
        shape: 'dot',
        size: 15
    }},
    edges: {{
        arrows: 'to'
    }},
    physics: {{
        enabled: true
    }}
}};

new vis.Network(container, data, options);
</script>
"""

    return f"""
<!DOCTYPE html>
<html>
<head></head>
<body>
{html_end}
{reports_html}
</div>
{error_html}
</div>
{script}
</body>
</html>
"""

class LinkAnalysisHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond(render_form())

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length).decode("utf-8")
        form_data = parse_qs(raw_body)

        urls = [
            normalize_input_url(form_data.get(f"url{index + 1}", [""])[0])
            for index in range(PAGE_COUNT)
        ]

        if any(not url for url in urls):
            self.respond(render_form(urls, "Please enter all 5 website URLs."), status=400)
            return

        canonical_urls = [canonicalize_url(url) for url in urls]
        if len(set(canonical_urls)) != PAGE_COUNT:
            self.respond(
                render_form(urls, "Please provide 5 distinct website URLs."),
                status=400,
            )
            return

        graph, page_reports, errors = build_graph(canonical_urls)
        pagerank = compute_pagerank(graph)
        self.respond(render_results(canonical_urls, graph, page_reports, pagerank, errors))

    def respond(self, html, status=200):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format_string, *args):
        return


def main():
    server = HTTPServer((HOST, PORT), LinkAnalysisHandler)
    print(f"Open http://{HOST}:{PORT} in your browser")
    print("Press Ctrl+C to stop the server")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
