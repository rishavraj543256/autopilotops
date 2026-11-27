"""Synthetic, read-only ERP. The only download is a fixed invoice fixture."""
from wsgiref.simple_server import make_server

from autopilotops.invoices import SANDBOX_CSV


def application(environ, start_response):
    path = environ.get("PATH_INFO")
    headers = [("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")]
    if environ.get("REQUEST_METHOD") != "GET":
        status, kind, body = "405 Method Not Allowed", "text/plain", b"Read-only sandbox"
        headers.append(("Allow", "GET"))
    elif path == "/":
        status, kind = "200 OK", "text/html; charset=utf-8"
        body = b'<!doctype html><html lang="en"><meta charset="utf-8"><title>Synthetic ERP</title><h1>Synthetic ERP</h1><a href="/invoices">Pending invoices</a></html>'
    elif path == "/invoices":
        status, kind = "200 OK", "text/html; charset=utf-8"
        body = b'<!doctype html><html lang="en"><meta charset="utf-8"><title>Pending invoices</title><h1>Pending invoices</h1><a href="/invoices.csv">Download pending invoices</a></html>'
    elif path == "/invoices.csv":
        status, kind, body = "200 OK", "text/csv; charset=utf-8", SANDBOX_CSV.encode()
        headers.append(("Content-Disposition", 'attachment; filename="pending-invoices.csv"'))
    else:
        status, kind, body = "404 Not Found", "text/plain", b"Unknown sandbox page"
    start_response(status, [*headers, ("Content-Type", kind), ("Content-Length", str(len(body)))])
    return [body]


if __name__ == "__main__":
    with make_server("127.0.0.1", 8765, application) as server:
        server.serve_forever()
