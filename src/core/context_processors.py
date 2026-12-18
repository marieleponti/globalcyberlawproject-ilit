from django.conf import settings
from core.data_downloads import downloads_enabled, files_for_view

def visualizations_ready(request):
    """
    Makes settings.VISUALIZATIONS_READY available in every template
    as `vis_ready`, e.g. {% if vis_ready.self_defense %}.

    In settings.py:

        VISUALIZATIONS_READY = {
            'use_of_force': False,     # hidden -> shows "Under Construction"
            'sovereignty': True,
            'nonintervention': True,
            'self_defense': False,     # hidden -> shows "Under Construction"
        }
    """
    return {
        'vis_ready': getattr(settings, 'VISUALIZATIONS_READY', {})
    }


def analytics(request):
    """
    Supplies the Umami tracking tag settings to base.html. Both are empty
    unless UMAMI_SCRIPT_URL and UMAMI_WEBSITE_ID are set in the environment,
    and base.html renders nothing in that case.
    """
    return {
        'umami_script_url': getattr(settings, 'UMAMI_SCRIPT_URL', ''),
        'umami_website_id': getattr(settings, 'UMAMI_WEBSITE_ID', ''),
    }


def data_downloads(request):
    """
    Supplies CSV download info to base.html:
      csv_downloads_enabled -- True when ENABLE_CSV_DOWNLOADS is on (nav link)
      data_files            -- the CSVs the current view uses, for the
                               "Download data" buttons. Empty when downloads
                               are off, the view uses no CSV, or its topic is
                               not ready (VISUALIZATIONS_READY).
    """
    if not downloads_enabled():
        return {'csv_downloads_enabled': False, 'data_files': []}
    match = getattr(request, 'resolver_match', None)
    view_name = getattr(match.func, '__name__', '') if match else ''
    return {'csv_downloads_enabled': True, 'data_files': files_for_view(view_name)}
