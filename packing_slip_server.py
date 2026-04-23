"""
Packing Slip Enlarger — Web Interface
--------------------------------------
Local web service for the warehouse team to upload shipping PDFs and download
enlarged versions.

Usage:
    python packing_slip_server.py

Then bookmark: http://localhost:5000

Requirements: flask, pymupdf (same as the CLI tool)
"""

from pathlib import Path
import tempfile
import os

from flask import Flask, render_template_string, request, send_file, jsonify
import fitz

# Import the core logic from the CLI tool
import sys
sys.path.insert(0, str(Path(__file__).parent))
from enlarge_packing_slip import enlarge

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50MB max

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Packing Slip Enlarger</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 20px;
        }
        .container {
            background: white;
            border-radius: 16px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            padding: 40px;
            max-width: 600px;
            width: 100%;
        }
        h1 {
            font-size: 28px;
            margin-bottom: 8px;
            color: #1a202c;
        }
        .subtitle {
            color: #718096;
            margin-bottom: 32px;
            font-size: 14px;
        }
        .drop-zone {
            border: 3px dashed #cbd5e0;
            border-radius: 12px;
            padding: 60px 20px;
            text-align: center;
            background: #f7fafc;
            cursor: pointer;
            transition: all 0.3s;
            margin-bottom: 20px;
        }
        .drop-zone:hover, .drop-zone.drag-over {
            border-color: #667eea;
            background: #edf2f7;
        }
        .drop-zone svg {
            width: 64px;
            height: 64px;
            margin-bottom: 16px;
            opacity: 0.5;
        }
        .drop-zone p {
            font-size: 16px;
            color: #4a5568;
            margin-bottom: 8px;
        }
        .drop-zone small {
            color: #a0aec0;
            font-size: 13px;
        }
        .file-list {
            margin-top: 20px;
        }
        .file-item {
            background: #f7fafc;
            padding: 12px 16px;
            border-radius: 8px;
            margin-bottom: 8px;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }
        .file-item.processing {
            background: #fef3c7;
        }
        .file-item.done {
            background: #d1fae5;
        }
        .file-item.error {
            background: #fee2e2;
        }
        .file-name {
            font-size: 14px;
            color: #2d3748;
            font-weight: 500;
            flex: 1;
        }
        .status {
            font-size: 12px;
            color: #718096;
            margin-left: 12px;
        }
        button {
            width: 100%;
            padding: 14px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            transition: transform 0.2s;
        }
        button:hover:not(:disabled) {
            transform: translateY(-2px);
        }
        button:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }
        .download-btn {
            background: #10b981;
            margin-top: 8px;
            padding: 10px;
            font-size: 14px;
        }
        input[type="file"] { display: none; }
    </style>
</head>
<body>
    <div class="container">
        <h1>📦 Packing Slip Enlarger</h1>
        <p class="subtitle">Make SKUs readable for your packing team</p>
        
        <div class="drop-zone" id="dropZone">
            <svg fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" 
                      d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"/>
            </svg>
            <p>Drag PDFs here or click to browse</p>
            <small>Supports single orders or batch files</small>
        </div>
        
        <input type="file" id="fileInput" accept=".pdf" multiple>
        
        <div class="file-list" id="fileList"></div>
        
        <button id="processBtn" disabled>Process Files</button>
    </div>

    <script>
        const dropZone = document.getElementById('dropZone');
        const fileInput = document.getElementById('fileInput');
        const fileList = document.getElementById('fileList');
        const processBtn = document.getElementById('processBtn');
        let selectedFiles = [];

        dropZone.onclick = () => fileInput.click();

        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(evt => {
            dropZone.addEventListener(evt, e => {
                e.preventDefault();
                e.stopPropagation();
            });
        });

        ['dragenter', 'dragover'].forEach(evt => {
            dropZone.addEventListener(evt, () => dropZone.classList.add('drag-over'));
        });

        ['dragleave', 'drop'].forEach(evt => {
            dropZone.addEventListener(evt, () => dropZone.classList.remove('drag-over'));
        });

        dropZone.addEventListener('drop', e => {
            const files = Array.from(e.dataTransfer.files).filter(f => f.name.endsWith('.pdf'));
            handleFiles(files);
        });

        fileInput.addEventListener('change', e => {
            handleFiles(Array.from(e.target.files));
        });

        function handleFiles(files) {
            selectedFiles = files;
            fileList.innerHTML = '';
            files.forEach((file, i) => {
                const div = document.createElement('div');
                div.className = 'file-item';
                div.innerHTML = `
                    <span class="file-name">${file.name}</span>
                    <span class="status" id="status-${i}">Ready</span>
                `;
                fileList.appendChild(div);
            });
            processBtn.disabled = files.length === 0;
        }

        processBtn.addEventListener('click', async () => {
            processBtn.disabled = true;
            processBtn.textContent = 'Processing...';

            for (let i = 0; i < selectedFiles.length; i++) {
                const file = selectedFiles[i];
                const statusEl = document.getElementById(`status-${i}`);
                const itemEl = statusEl.closest('.file-item');
                
                itemEl.classList.add('processing');
                statusEl.textContent = 'Processing...';

                try {
                    const formData = new FormData();
                    formData.append('file', file);

                    const response = await fetch('/process', {
                        method: 'POST',
                        body: formData
                    });

                    if (!response.ok) throw new Error('Processing failed');

                    const blob = await response.blob();
                    const url = window.URL.createObjectURL(blob);
                    const originalName = file.name.replace('.pdf', '');
                    const newName = `${originalName}_LARGE.pdf`;

                    itemEl.classList.remove('processing');
                    itemEl.classList.add('done');
                    statusEl.innerHTML = `
                        <a href="${url}" download="${newName}" 
                           style="color: #059669; text-decoration: underline; cursor: pointer;">
                            Download
                        </a>
                    `;
                } catch (err) {
                    itemEl.classList.remove('processing');
                    itemEl.classList.add('error');
                    statusEl.textContent = 'Error';
                    console.error(err);
                }
            }

            processBtn.disabled = false;
            processBtn.textContent = 'Process More Files';
        });
    </script>
</body>
</html>
"""


@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route('/process', methods=['POST'])
def process():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if not file.filename.endswith('.pdf'):
        return jsonify({'error': 'Only PDF files allowed'}), 400

    # Create temp files for processing
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp_input:
        file.save(tmp_input.name)
        input_path = Path(tmp_input.name)

    with tempfile.NamedTemporaryFile(suffix='_LARGE.pdf', delete=False) as tmp_output:
        output_path = Path(tmp_output.name)

    try:
        # Run the enlargement
        enlarge(input_path, output_path)
        
        # Send the file back
        response = send_file(
            output_path,
            as_attachment=True,
            download_name=file.filename.replace('.pdf', '_LARGE.pdf'),
            mimetype='application/pdf'
        )
        return response
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        # Cleanup temp files
        try:
            os.unlink(input_path)
        except:
            pass
        # Note: output_path cleanup happens after send_file completes


if __name__ == '__main__':
    print("\n" + "="*60)
    print("🚀 Packing Slip Enlarger — Web Interface")
    print("="*60)
    print("\n📍 Open this URL in your browser:")
    print("\n    http://localhost:5000")
    print("\n💡 Bookmark it for quick access")
    print("\n⏹  Press Ctrl+C to stop the server")
    print("="*60 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=False)
