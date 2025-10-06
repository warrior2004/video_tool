from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('videos/', include('video_processing.urls')),
    path('', include('users.urls')),
]