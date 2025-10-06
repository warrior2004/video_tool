import zipfile
import pandas as pd
import requests
import os
import concurrent.futures
import shutil
import ffmpeg
import re
from urllib.parse import urlparse, unquote

# Read the Excel file
def read_excel_file(file_path):
    try:
        df = pd.read_excel(file_path, engine="openpyxl")
        df = df.drop_duplicates()
        return df
    except Exception as e:
        print(f"Error reading Excel file: {e}")
        return None

# Helper function to get Google Drive direct download link
def get_google_drive_direct_download_link(gd_url):
    """
    Attempts to convert a Google Drive sharing URL to a direct download link.
    Recognizes various Google Drive URL formats and extracts the file ID.
    Then constructs a direct download link using the 'uc?export=download' pattern.
    """
    match = re.search(r'id=([a-zA-Z0-9_-]+)|/file/d/([a-zA-Z0-9_-]+)', gd_url)
    if match:
        file_id = match.group(1) or match.group(2) # Get the matched ID from either group
        return f"https://drive.google.com/uc?export=download&id={file_id}"
    return None

# Download a single video
def download_video(url, output_folder):
    """
    Downloads a single video from a given URL to the specified output folder.
    Includes logic for Google Drive direct downloads and robust error handling.

    Args:
        url (str): The URL of the video to download.
        output_folder (str): The directory where the video will be saved.

    Returns:
        tuple: A tuple containing (success (bool), status_message (str)).
    """
    if pd.isna(url):
        return False, "Skipped (empty URL)"

    original_url = url # Keep original URL for logging and filename derivation
    effective_url = url # The URL that will actually be used for the request

    # Check if it's a Google Drive link and try to convert to a direct download link
    if "drive.google.com" in url or "docs.google.com" in url:
        direct_link = get_google_drive_direct_download_link(url)
        if direct_link:
            effective_url = direct_link
            print(f"  Detected Google Drive link. Converting to direct download: {effective_url}")
        else:
            return False, f"Could not derive direct download link for Google Drive URL: {original_url}. Ensure it's a shareable link."

    # Extract filename from the original URL and sanitize it for file system compatibility
    filename = extract_filename_from_url(original_url)
    if not filename: # Fallback if initial extraction fails
        filename = sanitize_filename(f"downloaded_video_{hash(original_url)}.mp4") # Use hash for uniqueness

    filepath = os.path.join(output_folder, filename)

    if os.path.exists(filepath):
        print(f"  File '{filename}' already exists at '{filepath}'. Skipping download.")
        return True, "Already exists"

    try:
        print(f"Downloading: {filename} from {effective_url} (original: {original_url})")
        response = requests.get(effective_url, stream=True, timeout=60) # Increased timeout to 60 seconds
        response.raise_for_status() # Raise an HTTPError for bad responses (4xx or 5xx)

        # Check for Google Drive download confirmation page (sometimes happens for large files)
        # This page typically asks "Google Drive can't scan this file for viruses..."
        if "confirm=t" in response.url or "confirm=" in response.text:
            confirm_match = re.search(r'name="confirm" value="([^"]+)"', response.text)
            if confirm_match:
                confirm_token = confirm_match.group(1)
                effective_url_with_confirm = f"{effective_url}&confirm={confirm_token}"
                print(f"  Google Drive confirmation needed. Retrying with token: {effective_url_with_confirm}")
                response = requests.get(effective_url_with_confirm, stream=True, timeout=60)
                response.raise_for_status()
            else:
                return False, f"Google Drive confirmation page encountered, but could not find confirmation token for {filename}"

        # Ensure the response content-type is for a video or known downloadable type
        content_type = response.headers.get('Content-Type', '').lower()
        if not (content_type.startswith('video/') or content_type.startswith('application/octet-stream') or content_type.startswith('audio/')):
            # This is a heuristic. Some video servers might use generic content types.
            # If the download is consistently failing and saving HTML, this check can help.
            if "text/html" in content_type:
                 return False, f"Downloaded content is HTML, not a video: {filename}. Check URL or permissions."


        with open(filepath, 'wb') as file:
            for chunk in response.iter_content(chunk_size=8192):
                if not chunk: # Filter out keep-alive chunks if any
                    continue
                file.write(chunk)
        print(f"Finished downloading: {filename}")
        return True, "Downloaded"
    except requests.exceptions.Timeout:
        return False, f"Timeout error for {filename} from {effective_url}: Request timed out."
    except requests.exceptions.ConnectionError:
        return False, f"Connection error for {filename} from {effective_url}: Could not connect to host."
    except requests.exceptions.HTTPError as e:
        # Provide more specific error messages for common HTTP issues
        if e.response.status_code == 404:
            return False, f"HTTP Error 404 (Not Found) for {filename} from {effective_url}. The resource might not exist or the link is broken."
        elif e.response.status_code == 403:
            if "drive.google.com" in effective_url or "docs.google.com" in effective_url:
                return False, f"Google Drive Access Denied (403) for {filename}. Ensure file is shared publicly or check permissions."
            return False, f"HTTP Error 403 (Forbidden) for {filename} from {effective_url}. Access denied to the resource."
        return False, f"HTTP Error {e.response.status_code} for {filename} from {effective_url}: {e}. Check URL or server."
    except OSError as e:
        # Catch Invalid argument error specifically
        if e.errno == 22:
            return False, f"OS Error (Invalid Argument) for {filename}. The filename might contain invalid characters. Original filename attempt: {filename}. Error: {e}"
        return False, f"OS Error for {filename}: {e}"
    except Exception as e:
        return False, f"Unexpected error downloading {filename} from {effective_url}: {e}"


# Download videos in parallel
def download_videos(df, column_name, output_folder):
    """
    Downloads videos listed in a DataFrame column in parallel.

    Args:
        df (pd.DataFrame): The DataFrame containing video URLs.
        column_name (str): The name of the column containing video URLs.
        output_folder (str): The directory where downloaded videos will be saved.
    """
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)
        print(f"Created output folder: {output_folder}")
    else:
        print(f"Output folder already exists: {output_folder}")

    urls = df[column_name].dropna().tolist()
    total_urls = len(urls)

    if total_urls == 0:
        print("No video URLs found to download.")
        return

    print(f"Starting download of {total_urls} videos...")
    # Reduced max_workers to 5 to potentially alleviate network or OS resource issues
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
        futures = {executor.submit(download_video, url, output_folder): url for url in urls}
        for i, future in enumerate(concurrent.futures.as_completed(futures)):
            url = futures[future]
            try:
                success, status_msg = future.result()
                # Use a more generic way to get a displayable name for logs
                # Fallback to the full URL if basename extraction is not meaningful
                display_name = os.path.basename(url) if '/' in url else url
                print(f"[{i+1}/{total_urls}] {display_name}: {status_msg}")
            except Exception as e:
                print(f"[{i+1}/{total_urls}] Error processing {url}: {e}")
    print("All download tasks submitted. Waiting for completion...")


# Helper function to sanitize filenames
def sanitize_filename(filename):
    """
    Sanitizes a string to be a valid filename by replacing invalid characters.
    This is crucial for cross-platform compatibility (e.g., Windows vs. Linux).
    """
    # Define invalid characters for Windows filenames
    invalid_chars = r'[<>:"/\\|?*]'
    filename = re.sub(invalid_chars, '_', filename)
    # Remove leading/trailing spaces, periods which can cause issues
    filename = filename.strip(' .')
    # Ensure filename is not empty after sanitization
    if not filename:
        filename = "unnamed_file"
    return filename

# Extract filename from URL (now incorporates Google Drive ID extraction and sanitization)
def extract_filename_from_url(url):
    """
    Extracts a filename from a given URL and sanitizes it for file system use.
    Special handling for Google Drive URLs to use the file ID as part of the name.

    Args:
        url (str): The URL of the file.

    Returns:
        str: The sanitized filename, or a default unique name if extraction fails.
    """
    if pd.notna(url) and isinstance(url, str):
        # Handle Google Drive URLs specifically to get a reliable filename (using ID)
        if "drive.google.com" in url or "docs.google.com" in url:
            match = re.search(r'id=([a-zA-Z0-9_-]+)|/file/d/([a-zA-Z0-9_-]+)', url)
            if match:
                file_id = match.group(1) or match.group(2)
                # Append a default .mp4 extension for Google Drive files if not clearly specified
                return sanitize_filename(f"google_drive_file_{file_id}.mp4")
            else:
                # Fallback if Google Drive ID cannot be extracted, use hash for uniqueness
                return sanitize_filename(f"google_drive_unknown_{hash(url)}.mp4")

        # For non-Google Drive URLs, get the last part and remove query parameters
        filename_part = url.split("/")[-1].split("?")[0].strip()
        if not filename_part: # If split results in an empty string
            # Fallback if no valid filename part is found
            filename_part = f"downloaded_video_{hash(url)}.mp4"
        return sanitize_filename(filename_part)
    
    # Handle cases where URL is NaN or not a string
    return sanitize_filename(f"empty_or_invalid_url_video_{hash(url)}.mp4")



def get_video_resolution(filename, folder):
    if filename is None:
        print("Filename cannot be None.")
        return None
    
    filepath = os.path.join(folder, str(filename))
    
    if not os.path.exists(filepath):
        print(f"Error: Video file not found at '{filepath}'.")
        return None
    
    try:
        # Use ffmpeg.probe to get detailed information about the video file
        probe_info = ffmpeg.probe(filepath)
        
        # Iterate through streams to find the video stream
        video_stream = next((stream for stream in probe_info['streams'] 
                             if stream['codec_type'] == 'video'), None)
        
        if video_stream:
            width = video_stream.get('width')
            height = video_stream.get('height')
            if width is not None and height is not None:
                return f"{width}x{height}"
        
        print(f"No video stream found for '{filename}' or resolution not available.")
        return None
    
    except ffmpeg.Error as e:
        # ffmpeg-python raises its own error class for ffmpeg/ffprobe issues
        print(f"FFmpeg error processing '{filename}': {e.stderr.decode('utf-8').strip()}")
        return None
    except FileNotFoundError:
        print("Error: ffprobe not found. Please ensure FFmpeg is installed and in your system's PATH.")
        return None
    except Exception as e:
        print(f"An unexpected error occurred with ffmpeg-python for '{filename}': {e}")
        return None


def zip_folder(folder_path, zip_path):
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(folder_path):
            for file in files:
                abs_path = os.path.join(root, file)
                rel_path = os.path.relpath(abs_path, folder_path)
                zipf.write(abs_path, arcname=rel_path)

def process_videos(excel_file, video_url_column, creator_name_column, target_resolution="1080x1920"):
    output_folder = "downloaded_videos"
    target_folder = "1080x1920_videos"
    other_folder = "other_videos"
    zip_target = "1080x1920_videos.zip"
    zip_other = "other_videos.zip"

    # Clear previous results
    for folder in [output_folder, target_folder, other_folder]:
        if os.path.exists(folder):
            shutil.rmtree(folder)
    for zip_path in [zip_target, zip_other]:
        if os.path.exists(zip_path):
            os.remove(zip_path)

    # Read Excel file
    df = read_excel_file(excel_file.name)
    if df is None:
        return "Error reading Excel file.", None, None

    # Download videos
    download_videos(df, video_url_column, output_folder)

    # Extract filenames and resolutions
    df['Filename'] = df[video_url_column].apply(extract_filename_from_url)
    df['video_resolution'] = ''
    for index, row in df.iterrows():
        filename = row['Filename']
        if filename:
            resolution = get_video_resolution(filename, output_folder)
            df.at[index, 'video_resolution'] = resolution

    # Separate and move
    os.makedirs(target_folder, exist_ok=True)
    os.makedirs(other_folder, exist_ok=True)

    for filename in os.listdir(output_folder):
        source_path = os.path.join(output_folder, filename)
        if filename in df['Filename'].values:
            row = df[df['Filename'] == filename].iloc[0]
            resolution = row['video_resolution']
            dest = target_folder if resolution == target_resolution else other_folder
        else:
            print(f"Unknown file: {filename}")
            dest = "/content/unknown_files"
            os.makedirs(dest, exist_ok=True)
        shutil.move(source_path, os.path.join(dest, filename))

    # Rename target folder files
    for folder, expected_res in [(target_folder, target_resolution), (other_folder, None)]:
        for filename in os.listdir(folder):
            old_path = os.path.join(folder, filename)
            if filename in df['Filename'].values:
                row = df[df['Filename'] == filename].iloc[0]
                creator_name = row[creator_name_column]
                resolution = row['video_resolution']
                video_number = row.name + 1
                suffix = expected_res if folder == target_folder else resolution
                new_filename = f"{creator_name}_{video_number}_{suffix}.mp4"
                new_path = os.path.join(folder, new_filename)
                try:
                    os.rename(old_path, new_path)
                except Exception as e:
                    print(f"Rename error: {e}")
            else:
                print(f"Rename skipped: {filename}")

    # Zip folders
    zip_folder(target_folder, zip_target)
    zip_folder(other_folder, zip_other)

    target_files = os.listdir(target_folder)
    other_files = os.listdir(other_folder)

    return zip_target, zip_other