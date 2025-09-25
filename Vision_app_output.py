import sys
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.uic import loadUi
# from measurment import process_image
from PyQt5 import QtCore, QtGui
from pypylon import pylon
import cv2
import os
import pandas as pd
from Vision_set import Setting


class VisionApp_camera(QWidget):
    def __init__(self):
        super().__init__()

        loadUi("Vision_app_output.ui", self)

        # Load environment variables
        self.capture_frame = int(os.environ.get("CAPTURE_FRAME"))  # e.g., 480 (recommended)
        self.capture_time = int(os.environ.get("CAPTURE_TIME"))    # e.g., 1000 ms (1 second)
        self.save_folder = os.environ.get("SAVE_FOLDER")           # e.g., "path/to/save"
        self.excel_name = os.environ.get("EXCEL_NAME")             # e.g., "results.xlsx"
        self.video_path = os.environ.get("VIDEO_PATH")             # e.g., "video.avi"

        # Timer for UI frame updates
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30)  # Update every 30 milliseconds

        # Camera setup
        self.camera = pylon.InstantCamera(pylon.TlFactory.GetInstance().CreateFirstDevice())
        self.camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
        self.converter = pylon.ImageFormatConverter()
        self.converter.OutputPixelFormat = pylon.PixelType_BGR8packed
        self.converter.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned

        # Settings for periodic image capture
        self.capture_enabled = False
        self.capture_interval = self.capture_time
        self.capture_directory = self.save_folder
        self.capture_counter = 0

        # Video recording state
        self.video_writer = None
        self.video_fps = 30  # Adjust if needed
        self.is_recording = False

        os.makedirs(self.capture_directory, exist_ok=True)

        # Storage for layer data
        self.layers_df = pd.DataFrame(columns=[f"layer_{i + 1}" for i in range(10)])

        # Display (monitoring) frame size
        self.resize = self.capture_frame

        # Redundant but kept for consistency of naming
        self.excel_name = self.excel_name
        self.video_path = self.video_path

    def start(self):
        """Start periodic captures and video recording."""
        self.capture_enabled = True
        self.capture_counter = 0
        self.is_recording = True
        self.capture_image_timer()
        self.start_video_recording()

    def stop(self):
        """Stop periodic captures and video recording."""
        self.capture_enabled = False
        self.is_recording = False
        self.capture_image_timer()

        if self.video_writer:
            self.video_writer.release()

        # self.process_and_save_images()  # Temporarily disabled; too time-consuming

    def update_frame(self):
        """Grab latest frame and update the UI; also write video if recording."""
        grabResult = self.camera.RetrieveResult(self.capture_interval, pylon.TimeoutHandling_ThrowException)
        # Previously 5000; now uses self.capture_interval
        if grabResult.GrabSucceeded():
            image = self.converter.Convert(grabResult)
            img = image.GetArray()

            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

            # If recording, write frame to video file
            if self.is_recording:
                self.video_writer.write(img_rgb)

            # Convert to QPixmap for QLabel display
            h, w, ch = img_rgb.shape
            q_image = QImage(img_rgb.data, w, h, ch * w, QImage.Format_RGB888)
            pixmap = QPixmap.fromImage(q_image)

            p = pixmap.scaled(int(w * self.resize / h), self.resize, QtCore.Qt.IgnoreAspectRatio)
            self.imgLabel.setPixmap(p)

        grabResult.Release()

    def capture_image_timer(self):
        """Periodically capture and save images at the specified interval."""
        if self.capture_enabled:
            grabResult = self.camera.RetrieveResult(self.capture_interval, pylon.TimeoutHandling_ThrowException)

            if grabResult.GrabSucceeded():
                image = self.converter.Convert(grabResult)
                img = image.GetArray()
                image_resize = cv2.resize(img, (480, 480))  # Resize for saving

                # Save captured image
                timestamp = self.capture_counter * (self.capture_interval // 1000)
                filename = f"{self.capture_directory}/captured_image_{timestamp}s.jpg"
                cv2.imwrite(filename, image_resize)
                print(f"Image captured and saved: {filename}")

                # Example placeholder for layer processing:
                # layers = process_image(filename)
                # layers += [0] * (10 - len(layers))  # Ensure fixed length of 10
                # self.layers_df = self.layers_df.append(
                #     pd.Series(layers, index=self.layers_df.columns), ignore_index=True
                # )

                self.capture_counter += 1

            grabResult.Release()

            # Schedule next capture
            QTimer.singleShot(self.capture_interval, self.capture_image_timer)

    # def process_and_save_images(self):
    #     """Process all images in a directory and save results to Excel."""
    #     file_list = os.listdir(self.capture_directory_video)
    #     for filename in file_list:
    #         layers, _ = process_image(f"{self.capture_directory_video}/{filename}")
    #         layers += [0] * (10 - len(layers))
    #         self.layers_df = pd.concat(
    #             [self.layers_df, pd.Series(layers, index=self.layers_df.columns)],
    #             ignore_index=True
    #         )
    #     self.layers_df.to_excel(self.excel_name, index=False)

    def closeEvent(self, event):
        """Ensure camera stops grabbing when the window closes."""
        self.camera.StopGrabbing()
        event.accept()

    def start_video_recording(self):
        """Initialize the video writer for recording."""
        if self.is_recording:
            video_filename = self.video_path
            fourcc = cv2.VideoWriter_fourcc(*'XVID')
            video_resolution = (self.camera.Width.GetValue(), self.camera.Height.GetValue())

            # Initialize VideoWriter
            self.video_writer = cv2.VideoWriter(video_filename, fourcc, self.video_fps, video_resolution)


if __name__ == '__main__':
    app = QApplication(sys.argv)
    mainWin = VisionApp_camera()
    mainWin.show()
    sys.exit(app.exec_())
