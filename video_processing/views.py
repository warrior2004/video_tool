from django.shortcuts import render
from .forms import VideoProcessingForm
from .video_processing import process_videos
from django.core.files.storage import FileSystemStorage
from django.http import HttpResponse
import os
from django.conf import settings
from django.contrib.auth.decorators import login_required

@login_required
def serve_zip_file(request, file_name):
    file_path = os.path.join(settings.BASE_DIR, file_name)
    if os.path.exists(file_path):
        with open(file_path, 'rb') as file:
            response = HttpResponse(file.read(), content_type='application/zip')
            response['Content-Disposition'] = f'attachment; filename={os.path.basename(file_path)}'
            return response
    else:
        return HttpResponse("File not found", status=404)

@login_required
def video_processing_view(request):
    if request.method == 'POST':
        form = VideoProcessingForm(request.POST, request.FILES)
        if form.is_valid():
            excel_file = request.FILES['excel_file']
            fs = FileSystemStorage()
            filename = fs.save(excel_file.name, excel_file)
            uploaded_file_url = fs.path(filename)
            zip_target, zip_other = process_videos(excel_file, 'Video Link', 'Creator Name', '1080x1920')
            return render(request, 'video_processing/output.html', {
                'zip_target_path': '/videos/download/' + zip_target,
                'zip_other_path': '/videos/download/' + zip_other
            })
    else:
        form = VideoProcessingForm()
    return render(request, 'video_processing/index.html', {'form': form})