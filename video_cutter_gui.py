#!/usr/bin/env python3
"""
Video Cutter GUI - A modern graphical interface for cutting videos at timestamps
Uses PyQt6 for the GUI and FFmpeg for video processing
"""

import sys
import os
import threading
import subprocess
import queue
import time
from pathlib import Path
from typing import List, Optional, Dict
from datetime import datetime

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QComboBox, QListWidget,
    QProgressBar, QTabWidget, QTextEdit, QTreeWidget, QTreeWidgetItem,
    QFileDialog, QMessageBox, QStyle, QFrame, QSplitter
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QUrl
from PyQt6.QtGui import QIcon, QFont, QPalette, QColor

# Import the VideoCutter class from the original script
from video_cutter import VideoCutter

class VideoProcessingThread(QThread):
    progress = pyqtSignal(str)
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, cutter, timestamps, output_prefix, scale_arg, output_dir):
        super().__init__()
        self.cutter = cutter
        self.timestamps = timestamps
        self.output_prefix = output_prefix
        self.scale_arg = scale_arg
        self.output_dir = output_dir
        self.is_running = True

    def run(self):
        try:
            output_files = self.cutter.cut_video_with_progress(
                self.timestamps,
                self.output_prefix,
                self.scale_arg,
                self.output_dir,
                progress_callback=lambda msg: self.progress.emit(msg)
            )
            if self.is_running:
                self.finished.emit(output_files)
        except Exception as e:
            self.error.emit(str(e))

    def stop(self):
        self.is_running = False

class VideoCutterGUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Video Cutter")
        self.setMinimumSize(800, 600)
        
        # Variables
        self.input_file = ""
        self.output_prefix = "output"
        self.output_dir = os.path.expanduser("~/Documents/VideoCuts")
        self.scale_option = "No scaling"
        self.timestamps = []
        self.processing_thread = None
        
        # Create GUI elements
        self.setup_ui()
        
        # Check for FFmpeg
        self.check_ffmpeg()
        
        # Apply modern style
        self.apply_modern_style()

    def setup_ui(self):
        # Main widget and layout
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 20, 20, 20)

        # Input section
        input_group = QFrame()
        input_group.setFrameStyle(QFrame.Shape.StyledPanel)
        input_layout = QVBoxLayout(input_group)
        
        # Input file selection
        input_file_layout = QHBoxLayout()
        self.input_file_label = QLabel("Input Video:")
        self.input_file_entry = QLineEdit()
        self.input_file_entry.setPlaceholderText("Select a video file...")
        self.browse_button = QPushButton("Browse")
        self.browse_button.clicked.connect(self.browse_file)
        input_file_layout.addWidget(self.input_file_label)
        input_file_layout.addWidget(self.input_file_entry)
        input_file_layout.addWidget(self.browse_button)
        input_layout.addLayout(input_file_layout)

        # Output settings
        output_settings_layout = QHBoxLayout()
        
        # Output prefix
        prefix_layout = QVBoxLayout()
        prefix_layout.addWidget(QLabel("Output Prefix:"))
        self.prefix_entry = QLineEdit(self.output_prefix)
        prefix_layout.addWidget(self.prefix_entry)
        output_settings_layout.addLayout(prefix_layout)
        
        # Output directory
        dir_layout = QVBoxLayout()
        dir_layout.addWidget(QLabel("Output Directory:"))
        dir_input_layout = QHBoxLayout()
        self.dir_entry = QLineEdit(self.output_dir)
        self.dir_browse_button = QPushButton("Browse")
        self.dir_browse_button.clicked.connect(self.browse_output_dir)
        dir_input_layout.addWidget(self.dir_entry)
        dir_input_layout.addWidget(self.dir_browse_button)
        dir_layout.addLayout(dir_input_layout)
        output_settings_layout.addLayout(dir_layout)
        
        input_layout.addLayout(output_settings_layout)

        # Scale options
        scale_layout = QHBoxLayout()
        scale_layout.addWidget(QLabel("Scale:"))
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(["No scaling", "720p", "480p", "360p", "240p", "Custom"])
        self.scale_combo.currentTextChanged.connect(self.on_scale_change)
        scale_layout.addWidget(self.scale_combo)
        
        self.custom_scale_entry = QLineEdit("1280:720:1.5M")
        self.custom_scale_entry.setEnabled(False)
        scale_layout.addWidget(self.custom_scale_entry)
        
        input_layout.addLayout(scale_layout)
        layout.addWidget(input_group)

        # Timestamps section
        timestamps_group = QFrame()
        timestamps_group.setFrameStyle(QFrame.Shape.StyledPanel)
        timestamps_layout = QVBoxLayout(timestamps_group)
        
        # Add timestamp controls
        add_timestamp_layout = QHBoxLayout()
        self.timestamp_entry = QLineEdit()
        self.timestamp_entry.setPlaceholderText("Enter timestamp (HH:MM:SS, MM:SS, or SS)")
        self.add_timestamp_button = QPushButton("Add")
        self.add_timestamp_button.clicked.connect(self.add_timestamp)
        add_timestamp_layout.addWidget(self.timestamp_entry)
        add_timestamp_layout.addWidget(self.add_timestamp_button)
        timestamps_layout.addLayout(add_timestamp_layout)
        
        # Timestamps list
        self.timestamps_list = QListWidget()
        self.timestamps_list.setAlternatingRowColors(True)
        timestamps_layout.addWidget(self.timestamps_list)
        
        # Remove timestamp button
        self.remove_timestamp_button = QPushButton("Remove Selected")
        self.remove_timestamp_button.clicked.connect(self.remove_timestamp)
        timestamps_layout.addWidget(self.remove_timestamp_button)
        
        layout.addWidget(timestamps_group)

        # Action buttons
        buttons_layout = QHBoxLayout()
        self.preview_button = QPushButton("📋 Preview")
        self.preview_button.clicked.connect(self.show_preview)
        self.cut_button = QPushButton("Cut Video")
        self.cut_button.clicked.connect(self.start_cutting)
        self.stop_button = QPushButton("Stop")
        self.stop_button.clicked.connect(self.stop_cutting)
        self.stop_button.setEnabled(False)
        
        buttons_layout.addWidget(self.preview_button)
        buttons_layout.addWidget(self.cut_button)
        buttons_layout.addWidget(self.stop_button)
        layout.addLayout(buttons_layout)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        layout.addWidget(self.progress_bar)

        # Output tabs
        self.output_tabs = QTabWidget()
        
        # Log tab
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.output_tabs.addTab(self.log_text, "Process Log")
        
        # Results tab
        results_widget = QWidget()
        results_layout = QVBoxLayout(results_widget)
        
        self.results_tree = QTreeWidget()
        self.results_tree.setHeaderLabels(["File", "Size", "Location"])
        self.results_tree.setAlternatingRowColors(True)
        results_layout.addWidget(self.results_tree)
        
        results_buttons = QHBoxLayout()
        self.open_folder_button = QPushButton("Open Folder")
        self.open_folder_button.clicked.connect(self.open_output_folder)
        self.play_button = QPushButton("Play Selected")
        self.play_button.clicked.connect(self.play_selected_video)
        results_buttons.addWidget(self.open_folder_button)
        results_buttons.addWidget(self.play_button)
        results_layout.addLayout(results_buttons)
        
        self.output_tabs.addTab(results_widget, "Results")
        layout.addWidget(self.output_tabs)

        # Connect signals
        self.timestamp_entry.returnPressed.connect(self.add_timestamp)

    def apply_modern_style(self):
        # Set modern font
        font = QFont("Segoe UI", 10)
        QApplication.setFont(font)
        
        # Set modern palette
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53))
        palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Base, QColor(25, 25, 25))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53))
        palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53))
        palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
        palette.setColor(QPalette.ColorRole.Link, QColor(42, 130, 218))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218))
        palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)
        
        QApplication.setPalette(palette)
        
        # Set modern style
        self.setStyleSheet("""
            QMainWindow {
                background-color: #353535;
            }
            QFrame {
                background-color: #2d2d2d;
                border-radius: 5px;
                padding: 10px;
            }
            QPushButton {
                background-color: #2a82da;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #3292ea;
            }
            QPushButton:disabled {
                background-color: #666666;
            }
            QLineEdit, QComboBox {
                background-color: #1a1a1a;
                color: white;
                border: 1px solid #3a3a3a;
                border-radius: 4px;
                padding: 5px;
            }
            QListWidget, QTreeWidget {
                background-color: #1a1a1a;
                color: white;
                border: 1px solid #3a3a3a;
                border-radius: 4px;
            }
            QProgressBar {
                border: 1px solid #3a3a3a;
                border-radius: 4px;
                text-align: center;
                background-color: #1a1a1a;
            }
            QProgressBar::chunk {
                background-color: #2a82da;
            }
            QTabWidget::pane {
                border: 1px solid #3a3a3a;
                border-radius: 4px;
                background-color: #2d2d2d;
            }
            QTabBar::tab {
                background-color: #353535;
                color: white;
                padding: 8px 16px;
                border: 1px solid #3a3a3a;
                border-bottom: none;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
            }
            QTabBar::tab:selected {
                background-color: #2d2d2d;
            }
            QTextEdit {
                background-color: #1a1a1a;
                color: white;
                border: 1px solid #3a3a3a;
                border-radius: 4px;
            }
        """)

    def show_preview(self):
        """Show a preview window with segments that will be created."""
        # Validate inputs first
        if not self.input_file_entry.text():
            QMessageBox.critical(self, "Error", "Please select an input video file.")
            return
        
        if not self.timestamps:
            QMessageBox.critical(self, "Error", "Please add at least one timestamp.")
            return
        
        if not os.path.exists(self.input_file_entry.text()):
            QMessageBox.critical(self, "Error", "Input video file not found.")
            return
        
        # Get video info
        video_info = self.get_video_info()
        if not video_info:
            QMessageBox.critical(self, "Error", "Could not read video information.")
            return
        
        # Determine target resolution
        scale_option = self.scale_combo.currentText()
        target_res = None
        if scale_option == "Custom":
            custom = self.custom_scale_entry.text().split(":")
            if len(custom) >= 2:
                target_res = f"{custom[0]}x{custom[1]}"
        elif scale_option in ["720p", "480p", "360p", "240p"]:
            preset_map = {
                "720p": "1280x720",
                "480p": "854x480",
                "360p": "640x360",
                "240p": "426x240"
            }
            target_res = preset_map[scale_option]
        else:
            target_res = f"{video_info['width']}x{video_info['height']}"
        
        # Create preview window
        preview_window = QMainWindow(self)
        preview_window.setWindowTitle("Preview - Video Segments")
        preview_window.setMinimumSize(900, 700)
        
        # Main widget
        main_widget = QWidget()
        preview_window.setCentralWidget(main_widget)
        layout = QVBoxLayout(main_widget)
        
        # Video info
        info_group = QFrame()
        info_layout = QVBoxLayout(info_group)
        info_layout.addWidget(QLabel(f"File: {os.path.basename(self.input_file_entry.text())}"))
        info_layout.addWidget(QLabel(f"Duration: {video_info['duration']}"))
        info_layout.addWidget(QLabel(f"Original Resolution: {video_info['width']}x{video_info['height']}"))
        info_layout.addWidget(QLabel(f"Target Resolution: {target_res}"))
        layout.addWidget(info_group)
        
        # --- Video Player ---
        try:
            from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PyQt6.QtMultimediaWidgets import QVideoWidget
        except ImportError:
            QMessageBox.critical(self, "Error", "PyQt6 multimedia modules not installed. Please install PyQt6[full] or PyQt6.QtMultimedia.")
            return
        
        player_group = QFrame()
        player_layout = QVBoxLayout(player_group)
        video_widget = QVideoWidget()
        player_layout.addWidget(video_widget)
        layout.addWidget(player_group)
        
        media_player = QMediaPlayer()
        audio_output = QAudioOutput()
        media_player.setAudioOutput(audio_output)
        media_player.setVideoOutput(video_widget)
        media_player.setSource(QUrl.fromLocalFile(self.input_file_entry.text()))
        
        # --- Segments tree ---
        segments_group = QFrame()
        segments_layout = QVBoxLayout(segments_group)
        segments_layout.addWidget(QLabel("Segments to be created:"))
        
        self.segments_tree = QTreeWidget()
        self.segments_tree.setHeaderLabels(["Start", "End", "Duration", "Output File"])
        self.segments_tree.setAlternatingRowColors(True)
        segments_layout.addWidget(self.segments_tree)
        layout.addWidget(segments_group)
        
        # Populate segments
        self.populate_segments_preview(self.segments_tree, video_info)
        
        # --- Segment controls ---
        segment_controls = QHBoxLayout()
        seek_btn = QPushButton("Seek to Start")
        play_btn = QPushButton("Play Segment")
        segment_controls.addWidget(seek_btn)
        segment_controls.addWidget(play_btn)
        segments_layout.addLayout(segment_controls)
        
        # --- Segment selection logic ---
        def get_selected_segment():
            items = self.segments_tree.selectedItems()
            if not items:
                return None
            item = items[0]
            try:
                start = self.parse_time_str(item.text(0))
                end = self.parse_time_str(item.text(1))
                return start, end
            except Exception:
                return None
        
        def seek_to_start():
            seg = get_selected_segment()
            if seg:
                start, _ = seg
                media_player.setPosition(int(start * 1000))
        
        def play_segment():
            seg = get_selected_segment()
            if seg:
                start, end = seg
                media_player.setPosition(int(start * 1000))
                media_player.play()
                # Stop at segment end
                def stop_at_end():
                    if media_player.position() >= int(end * 1000):
                        media_player.pause()
                    else:
                        QTimer.singleShot(100, stop_at_end)
                stop_at_end()
        
        seek_btn.clicked.connect(seek_to_start)
        play_btn.clicked.connect(play_segment)
        
        preview_window.show()

    def parse_time_str(self, s):
        parts = s.split(":")
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        elif len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        else:
            return float(s)

    def get_video_info(self) -> Optional[Dict]:
        """Get video information using FFmpeg."""
        try:
            cmd = [
                "ffprobe",
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height,duration",
                "-of", "json",
                self.input_file_entry.text()
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                return None
                
            import json
            info = json.loads(result.stdout)
            stream = info['streams'][0]
            
            return {
                'width': stream['width'],
                'height': stream['height'],
                'duration': float(stream['duration'])
            }
        except Exception as e:
            self.log_message(f"Error getting video info: {str(e)}")
            return None

    def populate_segments_preview(self, tree: QTreeWidget, video_info: Dict):
        """Populate the segments preview tree with calculated segments."""
        tree.clear()
        
        # Sort timestamps and ensure 0.0 is present
        sorted_timestamps = sorted(self.timestamps)
        if not sorted_timestamps or sorted_timestamps[0] > 0.0:
            sorted_timestamps = [0.0] + sorted_timestamps
        
        # Add segments
        for i in range(len(sorted_timestamps)):
            start = sorted_timestamps[i]
            end = sorted_timestamps[i + 1] if i + 1 < len(sorted_timestamps) else video_info['duration']
            
            # Calculate duration
            duration = end - start
            
            # Format timestamps
            start_str = self.format_timestamp(start)
            end_str = self.format_timestamp(end)
            duration_str = self.format_timestamp(duration)
            
            # Create output filename
            output_file = f"{self.prefix_entry.text()}_{i+1}.mp4"
            
            # Add to tree
            item = QTreeWidgetItem([start_str, end_str, duration_str, output_file])
            tree.addTopLevelItem(item)
        
        # Resize columns
        for i in range(4):
            tree.resizeColumnToContents(i)

    def format_timestamp(self, seconds: float) -> str:
        """Format seconds into HH:MM:SS.mmm format."""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        seconds = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{seconds:06.3f}"

    def check_ffmpeg(self):
        """Check if FFmpeg is installed."""
        try:
            subprocess.run(["ffmpeg", "-version"], capture_output=True)
            self.log_message("FFmpeg found and ready to use.")
        except FileNotFoundError:
            QMessageBox.critical(self, "Error", "FFmpeg not found. Please install FFmpeg and try again.")
            sys.exit(1)

    def browse_file(self):
        """Open file dialog to select input video."""
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Select Video File",
            "",
            "Video Files (*.mp4 *.avi *.mkv *.mov *.wmv);;All Files (*.*)"
        )
        if file_name:
            self.input_file_entry.setText(file_name)
            self.log_message(f"Selected input file: {file_name}")

    def browse_output_dir(self):
        """Open directory dialog to select output directory."""
        dir_name = QFileDialog.getExistingDirectory(
            self,
            "Select Output Directory",
            self.output_dir
        )
        if dir_name:
            self.dir_entry.setText(dir_name)
            self.log_message(f"Selected output directory: {dir_name}")

    def on_scale_change(self, option: str):
        """Handle scale option change."""
        presets = {
            "720p": "1280:720:2M",
            "480p": "854:480:1M",
            "360p": "640:360:500K",
            "240p": "426:240:250K"
        }
        if option == "Custom":
            self.custom_scale_entry.setEnabled(True)
        elif option in presets:
            self.custom_scale_entry.setText(presets[option])
            self.custom_scale_entry.setEnabled(False)
        else:
            self.custom_scale_entry.setText("")
            self.custom_scale_entry.setEnabled(False)

    def add_timestamp(self):
        """Add a timestamp to the list."""
        timestamp = self.timestamp_entry.text().strip()
        if not timestamp:
            return
            
        try:
            seconds = self.timestamp_to_seconds(timestamp)
            if seconds is not None:
                self.timestamps.append(seconds)
                self.timestamps_list.addItem(timestamp)
                self.timestamp_entry.clear()
                self.log_message(f"Added timestamp: {timestamp}")
        except ValueError:
            QMessageBox.warning(self, "Invalid Timestamp", "Please enter a valid timestamp in HH:MM:SS, MM:SS, or SS format.")

    def remove_timestamp(self):
        """Remove selected timestamp from the list."""
        current_row = self.timestamps_list.currentRow()
        if current_row >= 0:
            self.timestamps.pop(current_row)
            self.timestamps_list.takeItem(current_row)
            self.log_message("Removed timestamp")

    def timestamp_to_seconds(self, timestamp: str) -> Optional[float]:
        """Convert timestamp string to seconds."""
        try:
            parts = timestamp.split(':')
            if len(parts) == 3:  # HH:MM:SS
                return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
            elif len(parts) == 2:  # MM:SS
                return float(parts[0]) * 60 + float(parts[1])
            else:  # SS
                return float(timestamp)
        except ValueError:
            return None

    def log_message(self, message: str):
        """Add a message to the log."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")

    def start_cutting(self):
        """Start the video cutting process."""
        if not self.input_file_entry.text():
            QMessageBox.critical(self, "Error", "Please select an input video file.")
            return
            
        if not self.timestamps:
            QMessageBox.critical(self, "Error", "Please add at least one timestamp.")
            return
            
        # Get scale argument
        scale_option = self.scale_combo.currentText()
        if scale_option == "Custom":
            scale_arg = self.custom_scale_entry.text()
        else:
            scale_arg = scale_option
            
        # Create output directory if it doesn't exist
        output_dir = self.dir_entry.text()
        os.makedirs(output_dir, exist_ok=True)
        
        # Create VideoCutter instance
        cutter = VideoCutter(self.input_file_entry.text())
        
        # Start processing thread
        self.processing_thread = VideoProcessingThread(
            cutter,
            self.timestamps,
            self.prefix_entry.text(),
            scale_arg,
            output_dir
        )
        
        # Connect signals
        self.processing_thread.progress.connect(self.log_message)
        self.processing_thread.finished.connect(self.cutting_finished)
        self.processing_thread.error.connect(self.cutting_error)
        
        # Update UI
        self.progress_bar.setRange(0, 0)  # Indeterminate progress
        self.cut_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.preview_button.setEnabled(False)
        
        # Start thread
        self.processing_thread.start()

    def cutting_finished(self, output_files: List[str]):
        """Handle cutting process completion."""
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.cut_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.preview_button.setEnabled(True)
        
        self.log_message("Video cutting completed successfully!")
        self.update_results_preview(output_files)
        
        # Switch to results tab
        self.output_tabs.setCurrentIndex(1)

    def cutting_error(self, error_message: str):
        """Handle cutting process error."""
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.cut_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.preview_button.setEnabled(True)
        
        QMessageBox.critical(self, "Error", f"An error occurred: {error_message}")

    def stop_cutting(self):
        """Stop the video cutting process."""
        if self.processing_thread and self.processing_thread.isRunning():
            self.processing_thread.stop()
            self.processing_thread.wait()
            
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.cut_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.preview_button.setEnabled(True)
            
            self.log_message("Video cutting stopped by user.")

    def open_output_folder(self):
        """Open the output folder in the system file explorer."""
        output_dir = self.dir_entry.text()
        if os.path.exists(output_dir):
            if sys.platform == 'win32':
                os.startfile(output_dir)
            elif sys.platform == 'darwin':  # macOS
                subprocess.run(['open', output_dir])
            else:  # Linux
                subprocess.run(['xdg-open', output_dir])
        else:
            QMessageBox.warning(self, "Error", "Output directory does not exist.")

    def play_selected_video(self):
        """Play the selected video in the results list."""
        selected_items = self.results_tree.selectedItems()
        if not selected_items:
            return
            
        video_path = selected_items[0].text(2)  # Location column
        if os.path.exists(video_path):
            if sys.platform == 'win32':
                os.startfile(video_path)
            elif sys.platform == 'darwin':  # macOS
                subprocess.run(['open', video_path])
            else:  # Linux
                subprocess.run(['xdg-open', video_path])
        else:
            QMessageBox.warning(self, "Error", "Selected video file not found.")

    def update_results_preview(self, output_files: List[str]):
        """Update the results tree with the output files."""
        self.results_tree.clear()
        
        for file_path in output_files:
            if os.path.exists(file_path):
                file_name = os.path.basename(file_path)
                file_size = os.path.getsize(file_path) / (1024 * 1024)  # Size in MB
                
                item = QTreeWidgetItem([
                    file_name,
                    f"{file_size:.2f} MB",
                    file_path
                ])
                self.results_tree.addTopLevelItem(item)
        
        # Resize columns
        for i in range(3):
            self.results_tree.resizeColumnToContents(i)

def main():
    app = QApplication(sys.argv)
    window = VideoCutterGUI()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
