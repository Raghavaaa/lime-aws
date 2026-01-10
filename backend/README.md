# Customer Counting Tool

A Python desktop application that counts unique customers in CCTV videos using YOLOv8n object detection and ByteTrack tracking.

## Features

- **Local Processing**: Runs entirely on your machine, no cloud dependencies
- **YOLOv8n Detection**: Uses the lightweight nano model for person detection
- **ByteTrack Tracking**: Tracks unique individuals across frames
- **Frame Sampling**: Processes 1 frame per second to reduce computational load
- **Streamlit GUI**: User-friendly web interface
- **Results Export**: Saves results to a text file

## Installation

1. **Clone or download** this repository
2. **Install Python 3.10+** if not already installed
3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

1. **Start the application**:
   ```bash
   streamlit run app.py
   ```

2. **Upload a video file** (.mp4, .mov, .avi)
3. **Click "Start Processing"**
4. **View results** showing the total number of unique customers detected
5. **Save results** to a text file if desired

## How It Works

1. **Video Input**: Accepts CCTV video files
2. **Frame Sampling**: Processes 1 frame every second to balance accuracy and performance
3. **Person Detection**: YOLOv8n detects people in each frame
4. **Tracking**: ByteTrack assigns unique IDs to each person
5. **Counting**: Tracks unique IDs to count total customers
6. **Output**: Displays total count and processing statistics

## Technical Details

- **Model**: YOLOv8n (nano) for person detection
- **Tracking**: ByteTrack for multi-object tracking
- **Frame Rate**: 1 frame per second processing
- **Classes**: Detects COCO class 0 (person)
- **Output**: Total unique customers detected

## Requirements

- Python 3.10+
- ultralytics>=8.0.0
- opencv-python>=4.8.0
- numpy>=1.24.0
- streamlit>=1.28.0
- supervision>=0.16.0
- Pillow>=9.5.0

## Example Output

```
Customer Counting Results
==============================
Video: sample_cctv.mp4
Total Customers Detected: 15
Processing Time: 45.32 seconds
Timestamp: 2024-01-15 14:30:25
```

## Notes

- Processing time depends on video length and system performance
- The app automatically downloads YOLOv8n model on first run
- Results are saved in the same directory as the application
- Supports common video formats: .mp4, .mov, .avi

## Troubleshooting

- **Slow processing**: Normal for longer videos, the app processes 1 frame per second
- **Model download**: First run may take longer due to model download
- **Memory issues**: Try with shorter videos or close other applications
- **Video format**: Ensure video file is not corrupted and in supported format