from django import forms

class VideoProcessingForm(forms.Form):
    excel_file = forms.FileField(label='Upload Excel File', widget=forms.FileInput(attrs={'class': 'shadow appearance-none border rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none '}))
    # video_url_column = forms.CharField(label='Column Name for Video URLs', initial='Video Link', widget=forms.TextInput(attrs={'class': 'shadow appearance-none border rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:shadow-outline'}))
    # creator_name_column = forms.CharField(label='Column Name for Creator Name', initial='Creator Name', widget=forms.TextInput(attrs={'class': 'shadow appearance-none border rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:shadow-outline'}))
    # target_resolution = forms.CharField(label='Target Resolution (e.g., 1080x1920)', initial='1080x1920', widget=forms.TextInput(attrs={'class': 'shadow appearance-none border rounded w-full py-2 px-3 text-gray-700 leading-tight focus:outline-none focus:shadow-outline'}))