from html import escape
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

HOST = "127.0.0.1"
PORT = 5000
PAGE_COUNT = 5
USER_AGENT = "Mozilla/5.0"

# ------------------ HTML PARSER ------------------
class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            for name, value in attrs:
                if name.lower() == "href" and value:
                    self.links.append(value.strip())

# ------------------ URL HELPERS ------------------
def normalize_input_url(url):
    url = url.strip()
    if not url:
        return ""
    if "://" not in url:
        url = "https://" + url
    return url

def canonicalize_url(url):
    parts = urlsplit(url)
    scheme = parts.scheme.lower() or "https"
    netloc = parts.netloc.lower()
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return urlunsplit((scheme, netloc, path, "", ""))

def short(url):
    return url.split("//")[-1][:30]

# ------------------ FETCH ------------------
def fetch_html(url):
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=10) as res:
        html = res.read().decode("utf-8", errors="ignore")
    return html

def extract_links(base, html):
    parser = LinkParser()
    parser.feed(html)
    links = []
    for link in parser.links:
        if link.startswith(("javascript:", "mailto:", "tel:")):
            continue
        abs_url = urljoin(base, link)
        if abs_url.startswith("http"):
            links.append(canonicalize_url(abs_url))
    return links

# ------------------ GRAPH ------------------
def build_graph(urls):
    graph = {u: set() for u in urls}
    reports = []
    errors = []

    for url in urls:
        try:
            html = fetch_html(url)
            links = extract_links(url, html)
            matched = [u for u in urls if u in links and u != url]

            graph[url].update(matched)

            reports.append({
                "url": url,
                "links": len(links),
                "matched": matched,
                "status": "OK"
            })

        except Exception as e:
            errors.append(f"{url}: {e}")
            reports.append({
                "url": url,
                "links": 0,
                "matched": [],
                "status": "Error"
            })

    return graph, reports, errors

# ------------------ PAGERANK ------------------
def pagerank(graph, d=0.85, iters=50):
    N = len(graph)
    pr = {k: 1/N for k in graph}

    for _ in range(iters):
        new = {}
        for page in graph:
            rank = (1 - d) / N
            for other in graph:
                if page in graph[other]:
                    rank += d * pr[other] / len(graph[other])
            new[page] = rank
        pr = new
    return pr

# ------------------ UI ------------------
def render_form(msg=""):
    inputs = "".join(
        f'<input name="url{i}" placeholder="https://example.com" required>'
        for i in range(PAGE_COUNT)
    )

    return f"""
    <html>
    <head>
    <title>Link Analysis</title>
    <style>
    body {{font-family:sans-serif;background:#f5f5f5;padding:20px}}
    .box {{background:white;padding:20px;border-radius:10px;max-width:600px;margin:auto}}
    input {{width:100%;padding:10px;margin:5px 0}}
    button {{padding:10px;background:#007bff;color:white;border:none;border-radius:5px}}
    </style>
    </head>
    <body>
    <div class="box">
    <h2>Enter 5 URLs</h2>
    <form method="post">
    {inputs}
    <button onclick="this.innerText='Loading...'">Analyze</button>
    </form>
    <p style="color:red;">{msg}</p>
    </div>
    </body>
    </html>
    """

# ------------------ RESULTS UI ------------------
def render_results(urls, graph, reports, pr, errors):
    ranked = sorted(pr.items(), key=lambda x: x[1], reverse=True)

    nodes = ",".join([f'{{id:"{u}",label:"{short(u)}"}}' for u in urls])
    edges = ",".join(
        f'{{from:"{u}",to:"{v}"}}'
        for u in graph for v in graph[u]
    )

    rows = "".join(
        f"<tr><td>{i}</td><td>{escape(u)}</td><td>{round(s,5)}</td></tr>"
        for i,(u,s) in enumerate(ranked,1)
    )

    report_html = "".join(
        f"<p><b>{escape(r['url'])}</b><br>Status:{r['status']}<br>Links:{r['links']}</p>"
        for r in reports
    )

    error_html = "".join(f"<p style='color:red'>{e}</p>" for e in errors)

    return f"""
<html>
<head>
<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
<style>
body {{font-family:sans-serif;background:#eef2f7}}
.container {{max-width:1000px;margin:auto}}
.card {{background:white;padding:20px;margin:20px;border-radius:10px}}
table {{width:100%;border-collapse:collapse}}
td,th {{border:1px solid #ccc;padding:8px;word-wrap:break-word}}
#net {{height:400px;border:1px solid #ccc}}
</style>
</head>

<body>
<div class="container">

<div class="card">
<h2>PageRank</h2>
<table>
<tr><th>Rank</th><th>URL</th><th>Score</th></tr>
{rows}
</table>
</div>

<div class="card">
<h2>Graph</h2>
<div id="net"></div>
</div>

<div class="card">
<h2>Reports</h2>
{report_html}
</div>

<div class="card">
<h2>Errors</h2>
{error_html}
</div>

</div>

<script>
var nodes = new vis.DataSet([{nodes}]);
var edges = new vis.DataSet([{edges}]);

new vis.Network(document.getElementById('net'),
{{nodes:nodes,edges:edges}},
{{edges:{{arrows:'to'}}}});
</script>

</body>
</html>
"""

# ------------------ SERVER ------------------
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.respond(render_form())

    def do_POST(self):
        size = int(self.headers.get("Content-Length",0))
        data = self.rfile.read(size).decode()
        form = parse_qs(data)

        urls = [normalize_input_url(form.get(f"url{i}",[""])[0]) for i in range(PAGE_COUNT)]

        if any(not u for u in urls):
            self.respond(render_form("Enter all URLs"),400)
            return

        urls = [canonicalize_url(u) for u in urls]

        graph, reports, errors = build_graph(urls)
        pr = pagerank(graph)

        self.respond(render_results(urls, graph, reports, pr, errors))

    def respond(self, html, status=200):
        body = html.encode()
        self.send_response(status)
        self.send_header("Content-Type","text/html")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

# ------------------ RUN ------------------
def main():
    server = HTTPServer((HOST,PORT),Handler)
    print(f"http://{HOST}:{PORT}")
    server.serve_forever()

if __name__=="__main__":
    main()