import base64
from flask import Flask, request, render_template
from PIL import Image
import numpy as np
import io
import cv2
import onnxruntime as ort
from torchvision import transforms
import torch

app = Flask(__name__, template_folder='templates')

########################
#### 
#### Set Session with ONNX
####
########################

model_directory = "./model/vit_set_augmentation_model_2.onnx"

ort_session = ort.InferenceSession(model_directory)

def predict(image_tensor):
    ort_inputs = {ort_session.get_inputs()[0].name: image_tensor.numpy()}
    ort_outs = ort_session.run(None, ort_inputs)
    return ort_outs[0]

# Interferences Sampler
test_sampler = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=[0.485, 0.456, 0.406],std=[0.229, 0.224, 0.225])
])

# Class Labels
class_labels = [0,1,2,3,4]

########################
#### 
#### RENDER FLASK PAGE
####
########################


# Landing Page
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/about')
def about():
    return render_template('about.html')

# Identify page
@app.route('/identify', methods=['GET', 'POST'])
def identify():
    if request.method == 'POST':
        file = request.files['image']
        if file:
            image = Image.open(file.stream).convert('RGB')
            to_cv2 = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            gray = cv2.cvtColor(to_cv2, cv2.COLOR_BGR2GRAY)
            _, mask = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY_INV)
            mask_inv = cv2.bitwise_not(mask)

            # --- Noise removal ---
            # Remove small specks using morphological opening
            kernel = np.ones((3, 3), np.uint8)
            mask_clean = cv2.morphologyEx(mask_inv, cv2.MORPH_OPEN, kernel, iterations=2)
            mask_clean = cv2.morphologyEx(mask_clean, cv2.MORPH_CLOSE, kernel, iterations=2)

            # Apply mask to original image
            grain = cv2.bitwise_and(to_cv2, to_cv2, mask=mask_clean)
            final_image = grain

            # Convert to grayscale for model input
            after_grayscale = cv2.cvtColor(final_image, cv2.COLOR_BGR2GRAY)
            whitening_sample = cv2.cvtColor(after_grayscale, cv2.COLOR_GRAY2BGR)

            final_sample = cv2.resize(whitening_sample, (224, 224))


            # Convert to PIL Image for further processing
            final_image = Image.fromarray(cv2.cvtColor(final_sample, cv2.COLOR_BGR2RGB))
            # Preprocess the image
            input_tensor = test_sampler(final_image).unsqueeze(0)  # Add batch dimension
            
            # Run inference
            ort_inputs = {ort_session.get_inputs()[0].name: input_tensor.numpy().astype(np.float32)}
            ort_outs = ort_session.run(None, ort_inputs)
            output = ort_outs[0][0]  # Get output of first item in batch

            predicted = np.argmax(output)
            predicted_class = class_labels[predicted]
            model_accuracy = round(np.max(torch.nn.functional.softmax(torch.tensor(output), dim=0).numpy()) * 100, 2)

            # Convert image to base64 for rendering
            buffered = io.BytesIO()
            image.save(buffered, format="JPEG")
            image_bytes = buffered.getvalue()
            image_base64 = base64.b64encode(image_bytes).decode('utf-8')
            image_render = f"data:image/jpeg;base64,{image_base64}"
            # Render the result page with the image and prediction
            return render_template('hasil-identifikasi.html', image=image_render, predicted_class=predicted_class, final_accuracy=model_accuracy)
    return render_template('identifikasi.html')
if __name__ == '__main__':
    app.run(debug=False)