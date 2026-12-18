# Download views -- add to core/views.py (or keep as core/downloads_views.py
# and import from urls.py).
#
# Only the allowlisted CSVs (see core/data_downloads.py: the files the views
# use, minus third-party ones) can be downloaded, one by one or all together
# as a ZIP. The URL carries a short key (e.g. /downloads/uof-aug2026/),
# never a path, so no other file on the server is reachable.
#
# OFF by default: everything returns 404 unless settings.ENABLE_CSV_DOWNLOADS
# is True.

import io
import zipfile

from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from core.data_downloads import available_csvs, downloads_enabled

ZIP_NAME = "gclp-national-statements-data.zip"


def _check_enabled():
    if not downloads_enabled():
        raise Http404()


@require_GET
def downloads_page(request):
    """Page that lists every downloadable CSV plus a 'download all' link."""
    _check_enabled()
    files = [{"key": key, "name": path.name} for key, path in available_csvs().items()]
    return render(request, "core/downloads.html", {"files": files})


@require_GET
def download_csv(request, key):
    """Send one CSV from DATA_DIR as a file download."""
    _check_enabled()
    path = available_csvs().get(key)
    if path is None:
        raise Http404("Unknown dataset")
    return FileResponse(
        open(path, "rb"),
        as_attachment=True,
        filename=path.name,
        content_type="text/csv; charset=utf-8",
    )


@require_GET
def download_all_csvs(request):
    """Send every CSV from DATA_DIR in one ZIP file."""
    _check_enabled()
    csvs = available_csvs()
    if not csvs:
        raise Http404("No datasets available")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in csvs.values():
            zf.write(path, arcname=path.name)

    response = HttpResponse(buffer.getvalue(), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{ZIP_NAME}"'
    return response