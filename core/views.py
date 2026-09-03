'''
Core views for SCSI, including the lightweight, database-free healthcheck endpoint.
'''

from django.http import JsonResponse
from django.views import View


class HealthCheckView(View):
    '''
    Lightweight healthcheck endpoint complying with Section 30 and AC-06 of PRD.
    Does NOT query database, broker, or cache.
    Returns HTTP 200 as long as the web process is running and able to handle requests.
    '''

    def get(self, request, *args, **kwargs):
        return JsonResponse(
            {
                'status': 'healthy',
                'service': 'scsi-web',
            },
            status=200,
        )


health_check = HealthCheckView.as_view()
