import coremltools as ct
import onnx
import numpy as np

# Load the ONNX model
onnx_model = onnx.load("arcface.onnx")

print("🚀 Converting arcface.onnx to CoreML...")

# Convert using the ml_program format (modern approach)
model = ct.convert(
    onnx_model,
    convert_to="mlprogram",  # Use the newer ML Program format
    inputs=[
        ct.TensorType(
            name="input_1",
            shape=(1, 3, 112, 112)
        )
    ],
    compute_units=ct.ComputeUnit.ALL  # Use CPU, GPU, and Neural Engine
)

# Save the model
model.save("arcface_resnet50.mlpackage")
print("✅ SUCCESS! Model saved as arcface_resnet50.mlpackage")
print("📱 Drag this into your Xcode project")