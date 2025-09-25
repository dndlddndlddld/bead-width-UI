import sys
import time
import numpy
import cv2
import os
import pandas as pd
import subprocess
import natsort

# PyQt5 modules
from PyQt5.QtWidgets import *
from PyQt5 import uic
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import *
from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.uic import loadUi
from PyQt5 import QtCore, QtGui
from pypylon import pylon

from measurement import process_image

import tkinter as tk
from tkinter import filedialog


# Measurement Setting UI
class Setting_measurement(QWidget):
    def __init__(self):
        super().__init__()

        # Open file dialog to select an image file (no Tk window shown)
        root = tk.Tk()
        root.withdraw()
        self.file_path = filedialog.askopenfilename(
            title="Select an image",
            filetypes=[("Image files", "*.png;*.jpg;*.jpeg")]
        )

        # Load setting UI
        loadUi("test.ui", self)
        self.show()

        # Filter parameters
        self.canny1 = 0
        self.canny2 = 0
        self.thresh = 0
        self.brightness = 0

        # ROI parameters
        self.roi_x = 0
        self.roi_y = 0
        self.roi_w = 0
        self.roi_h = 0

        # Resize for analysis
        self.resize_ms = 600
        # Resize for preview display
        self.resize_test = 480

        self.xlsx_name = None
        self.distance = 0
        self.folder_name = None

        self.layers_df = pd.DataFrame()

    # When threshold slider/value changes
    def slot_thresh(self, data):
        self.thresh = data
        print(data)
        image_resize, _ = self.measurement(self.file_path)

        # Convert NumPy array to QImage
        height, width, channel = image_resize.shape
        bytes_per_line = 3 * width
        q_image = QImage(image_resize.data, width, height, bytes_per_line, QImage.Format_RGB888)

        # Convert QImage to QPixmap and set to imgLabel
        pixmap = QPixmap.fromImage(q_image)
        self.imgLabel.setPixmap(pixmap)

    # When "Confirm" button is pressed, read parameters and run analysis
    def slot_check(self):
        try:
            self.roi_x = int(self.roix.toPlainText())
            self.roi_y = int(self.roiy.toPlainText())
            self.roi_w = int(self.roiw.toPlainText())
            self.roi_h = int(self.roih.toPlainText())
            self.resize_ms = int(self.resize.toPlainText())
            self.xlsx_name = str(self.xlsxname.toPlainText())
            self.distance = int(self.workingdistance.toPlainText())
            self.folder_name = str(self.foldername.toPlainText())

            print('1')
            image_resize, _ = self.measurement(self.file_path)
            print('2')

            # Convert NumPy array to QImage
            height, width, channel = image_resize.shape
            print('3')
            bytes_per_line = 3 * width
            print('4')
            q_image = QImage(image_resize.data, width, height, bytes_per_line, QImage.Format_RGB888)
            print('5')

            # Convert QImage to QPixmap and set to imgLabel
            pixmap = QPixmap.fromImage(q_image)
            print('6')
            self.imgLabel.setPixmap(pixmap)
            print('7')

        except Exception as e:
            print(self.resize_ms)
            print("Invalid input")
            print(e)

    def slot_complete(self):
        # Export parameters as environment variables (if used elsewhere)
        # os.environ["CANNY1"] = str(self.canny1)
        # os.environ["CANNY2"] = str(self.canny2)
        os.environ["THRESH"] = str(self.thresh)
        os.environ["BRIGHTNESS"] = str(self.brightness)
        os.environ["ROIX"] = str(self.roi_x)
        os.environ["ROIY"] = str(self.roi_y)
        os.environ["ROIW"] = str(self.roi_w)
        os.environ["ROIH"] = str(self.roi_h)
        os.environ["RESIZE"] = str(self.resize_ms)
        os.environ["DISTANCE"] = str(self.distance)

        # Iterate over folder, process files, and save results to Excel
        file_list = os.listdir(self.folder_name)
        file_list2 = natsort.natsorted(file_list)

        for filename in file_list2:
            layers = process_image(f"{self.folder_name}/{filename}")
            column_names = [f"layer_{i + 1}" for i in range(len(layers))]
            row_data = pd.Series(layers, index=column_names)
            self.layers_df = pd.concat([self.layers_df, row_data.to_frame().T], ignore_index=True)

        self.layers_df.to_excel(self.xlsx_name, index=False)
        print("Excel file saved.")

    def measurement(self, imgname):
        """Run the measurement pipeline and return preview image and layer values."""
        # Load and resize image for analysis
        img = cv2.imread(imgname)
        image_resize = cv2.resize(img, (self.resize_ms, self.resize_ms))

        # Crop ROI
        image_cropped = image_resize[self.roi_y:self.roi_y + self.roi_h, self.roi_x:self.roi_x + self.roi_w]

        # Filtering
        img_filter = cv2.bilateralFilter(image_cropped, 10, 40, 20)

        # Extract a 1-pixel-high horizontal ROI for length measurement
        def roi1(image, x1, y1, w1, h1):
            _roi = image[y1:y1 + h1, x1:x1 + w1]
            b, g, r = cv2.split(_roi)
            a = g
            return a

        # Cluster contiguous non-255 segments along the 1D line
        def cluster(a):
            segs = [[]]
            cnt = 0
            flag = 0
            for i in a[0]:
                if not i >= 255:
                    if flag >= 2:
                        cnt += 1
                        flag = 0
                        segs.append([])
                    segs[cnt].append(i)
                else:
                    flag += 1
            return segs

        # Thresholding (binary)
        pix = self.thresh
        ret, thresh = cv2.threshold(img_filter, pix, 255, cv2.THRESH_BINARY)

        # Edge detection
        image_canny = cv2.Canny(thresh, 30, 100)

        # Draw contours on cropped image
        cnts = cv2.findContours(image_canny, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cnts = cnts[0] if len(cnts) == 2 else cnts[1]
        for c in cnts:
            cv2.drawContours(image_cropped, [c], 0, (0, 255, 0), 2)

        # Analyze length along a horizontal scanline (y + 100) within the ROI
        a1 = roi1(image_resize, self.roi_x, self.roi_y + 100, self.roi_w, 1)  # TODO: adjust offset as needed
        b1 = cluster(a1)

        # Convert pixel lengths to physical units using distance calibration
        layers = []
        i = 0
        while i < len(b1):
            layer = (len(b1[i])) * (self.distance / 468)  # scale factor from calibration
            layers.append(layer)
            i += 1

        print(layers)

        # Draw analysis regions for visualization
        cv2.rectangle(
            image_resize,
            (self.roi_x, self.roi_y),
            (self.roi_x + self.roi_w, self.roi_y + self.roi_h),
            (255, 0, 0),
            1
        )
        cv2.rectangle(
            image_resize,
            (self.roi_x, self.roi_y + 100),
            (self.roi_x + self.roi_w, self.roi_y + 101),
            (255, 0, 0),
            1
        )

        # Resize analysis image for preview display
        image_resize2 = cv2.resize(image_resize, (self.resize_test, self.resize_test))

        return image_resize2, layers


if __name__ == '__main__':
    app = QApplication(sys.argv)
    mainWin = Setting_measurement()
    mainWin.show()
    sys.exit(app.exec_())
