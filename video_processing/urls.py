from django.urls import path
from . import views
from django.http import HttpResponse

def sample_excel_file(request):
    with open('sample_file.xlsx', 'rb') as file:
        response = HttpResponse(file.read(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = 'attachment; filename=sample_file.xlsx'
        return response

urlpatterns = [
    path('', views.video_processing_view, name='video_processing_view'),
    path('download/<str:file_name>/', views.serve_zip_file, name='serve_zip_file'),
    path('sample_excel_file/', sample_excel_file, name='sample_excel_file'),
]