# core/data_downloads.py
#
# Single place that knows which CSVs can be downloaded and which CSVs each
# visualization view uses. Used by the /downloads/ views and by the
# context processor that shows "Download data" buttons on each page.

from pathlib import Path

from django.conf import settings
from django.utils.text import slugify

# Same folder data_loader.py reads from.
DATA_DIR = Path(settings.BASE_DIR) / "data"

# CSV files, as named in data_loader.py
UOF = "uof-aug2026.csv"
UOF_CIT = "uof_citations_extracted-aug2026.csv"
SOV = "sovereignty-aug2026.csv"
SOV_CIT = "sovereignty_citations_extracted-july2026.csv"
NONINT = "nonintervention-aug2026.csv"
NONINT_CIT = "nonintervention_citations_extracted-aug2026.csv"
SD = "selfdefense-aug2026.csv"
SD_CIT = "selfdefense_citations_extracted-aug2026.csv"
EU = "eu-states.csv"
NATO = "NATO_EU_Member.csv"
DEM = "democracy-index-eiu.csv"
STATEMENTS = "statements_by_year_choropleth.csv"

# Third-party datasets: used by some views but never offered for download
# (not on the view buttons, not on /downloads/, not in the ZIP).
THIRD_PARTY_FILES = {DEM, NATO}

# Public CSVs that no view uses but the team wants downloadable anyway.
# Empty for now. Anything not used by a view (VIEW_DATA_FILES) and not
# listed here is never downloadable -- e.g. internal working files such as
# sharepoint_links_to_replace.csv or uof_transposed-*.csv.
EXTRA_PUBLIC_FILES = set()

# Topic of each topic-specific CSV, using the keys of
# settings.VISUALIZATIONS_READY. While a topic is not ready ("Under
# Construction"), its CSVs are not downloadable anywhere either.
# Files not listed here (e.g. eu-states.csv) don't depend on a topic.
FILE_TOPIC = {
    UOF: "use_of_force",
    UOF_CIT: "use_of_force",
    SOV: "sovereignty",
    SOV_CIT: "sovereignty",
    NONINT: "nonintervention",
    NONINT_CIT: "nonintervention",
    SD: "self_defense",
    SD_CIT: "self_defense",
}


def _topic_ready(filename):
    topic = FILE_TOPIC.get(filename)
    if topic is None:
        return True
    return bool(getattr(settings, "VISUALIZATIONS_READY", {}).get(topic, False))

# View function name (as in views.py) -> CSVs that view loads.
# Keep in sync with views.py: when a view starts loading another CSV, add it here.
VIEW_DATA_FILES = {
    # Use of Force
    "uof_sankey": [UOF, UOF_CIT],
    "uof_demscore_sankey": [UOF, DEM, UOF_CIT],
    "uof_scatter": [UOF, UOF_CIT],
    "uof_by_state_scatter": [UOF, UOF_CIT],
    "eu_comparison_uof_view": [UOF, EU, UOF_CIT],
    "uof_q8_nato_sankey": [UOF, NATO],
    "uof_q8_sunburst": [UOF, NATO],
    # Sovereignty
    "uof_sov_parallel_categories": [UOF, SOV],
    "eu_comparison_sov_view": [SOV, EU, SOV_CIT],
    "eu_non_eu_comparison_sov_view": [SOV, EU, SOV_CIT],
    "sovereignty_sankey": [SOV, SOV_CIT],
    "sov_demscore_sankey": [SOV, DEM, SOV_CIT],
    "sovereignty_by_state_scatter": [SOV, SOV_CIT],
    # Non-intervention
    "nonintervention_sankey": [NONINT, NONINT_CIT],
    "nonintervention_demscore_sankey": [NONINT, DEM, NONINT_CIT],
    "nonint_by_state_scatter": [NONINT, NONINT_CIT],
    "eu_comparison_nonint_view": [NONINT, EU, NONINT_CIT],
    "eu_non_eu_comparison_nonint_view": [NONINT, EU, NONINT_CIT],
    # Self-defense
    "selfdefense_sankey": [SD, SD_CIT],
    "selfdefense_demscore_sankey": [SD, DEM, SD_CIT],
    "eu_comparison_selfdefense_view": [SD, EU, SD_CIT],
    "eu_non_eu_comparison_selfdefense_view": [SD, EU, SD_CIT],
    "selfdefense_by_state_scatter": [SD, SD_CIT],
    # Other
    "statements_choropleth": [STATEMENTS],
}


def downloads_enabled():
    return getattr(settings, "ENABLE_CSV_DOWNLOADS", False)


def csv_key(filename):
    """Short URL key for a CSV, e.g. 'uof-aug2026.csv' -> 'uof-aug2026'."""
    return slugify(Path(filename).stem)


def public_files():
    """Allowlist: every CSV a view uses, plus EXTRA_PUBLIC_FILES, minus
    third-party files. Only these can ever be downloaded."""
    used_by_views = {f for files in VIEW_DATA_FILES.values() for f in files}
    return (used_by_views | EXTRA_PUBLIC_FILES) - THIRD_PARTY_FILES


def available_csvs():
    """{key: path} for the allowlisted CSVs that exist in DATA_DIR and whose
    topic is ready (see FILE_TOPIC), sorted by name."""
    result = {}
    for filename in sorted(public_files()):
        path = DATA_DIR / filename
        if path.is_file() and _topic_ready(filename):
            result[csv_key(filename)] = path
    return result


def files_for_view(view_name):
    """[{'key', 'name'}] of the existing CSVs a view uses, in mapping order."""
    available = available_csvs()
    files = []
    for filename in VIEW_DATA_FILES.get(view_name, []):
        key = csv_key(filename)
        if key in available:
            files.append({"key": key, "name": available[key].name})
    return files