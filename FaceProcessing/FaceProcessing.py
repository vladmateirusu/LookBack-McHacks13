import cv2
from FindFace import identify_face

# Load test image with OpenCV (BGR)
print("Loading test image...")
img = cv2.imread("data/r.png")

if img is None:
    raise RuntimeError("Failed to load test.jpg")

print("Test Img loaded, starting identification...")

name, confidence, url = identify_face(img)

if name is None:
    print("No match found")
else:
    print(f"Match: {name} ({confidence}%)")
