
import { useState, useRef } from 'react';
import { uploadFile } from '../services/fileService';

const MAX_FILE_SIZE = 10 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [
    '.pdf', '.doc', '.docx', '.rtf',
    '.xlsx', '.xls', '.xlsm', '.csv',
    '.txt', '.text', '.md', '.rst',
    '.zip',
    '.jpg', '.jpeg', '.png', '.gif', '.webp'
];

function formatFileSize(bytes) {
    if (bytes < 1024) return `${bytes} Bytes`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;

    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getFileExtension(filename) {
    const lastDot = filename.lastIndexOf('.');
    return lastDot >= 0 ? filename.substring(lastDot).toLowerCase() : '';
}

function FileUpload({ onUploadSuccess }) {
    const [selectedFile, setSelectedFile] = useState(null);
    const [description, setDescription] = useState('');
    const [message, setMessage] = useState('');
    const [messageType, setMessageType] = useState('');
    const [isUploading, setIsUploading] = useState(false);
    const [isDragging, setIsDragging] = useState(false);

    const fileInputRef = useRef(null);

    const validateAndSelectFile = (file) => {
        if (!file) return;

        setMessage('');
        setMessageType('');

        if (file.size > MAX_FILE_SIZE) {
            setSelectedFile(null);
            setMessage('File size exceeds the 10 MB limit.');
            setMessageType('error');

            if (fileInputRef.current) {
                fileInputRef.current.value = '';
            }
            return;
        }

        const extension = getFileExtension(file.name);

        if (!ALLOWED_EXTENSIONS.includes(extension)) {
            setSelectedFile(null);
            setMessage('This file format is not supported.');
            setMessageType('error');

            if (fileInputRef.current) {
                fileInputRef.current.value = '';
            }
            return;
        }

        setSelectedFile(file);
    };

    const handleFileChange = (event) => {
        validateAndSelectFile(event.target.files[0]);
    };

    const handleDragOver = (event) => {
        event.preventDefault();
        if (!isUploading) setIsDragging(true);
    };

    const handleDragLeave = (event) => {
        event.preventDefault();
        setIsDragging(false);
    };

    const handleDrop = (event) => {
        event.preventDefault();
        setIsDragging(false);

        if (isUploading) return;

        const file = event.dataTransfer.files[0];

        if (event.dataTransfer.files.length > 1) {
            setMessage('Please upload one file at a time.');
            setMessageType('error');
            return;
        }

        validateAndSelectFile(file);
    };

    const removeSelectedFile = () => {
        setSelectedFile(null);
        setMessage('');
        setMessageType('');

        if (fileInputRef.current) {
            fileInputRef.current.value = '';
        }
    };

    const handleUpload = async () => {
        if (!selectedFile) {
            setMessage('Please select a file first.');
            setMessageType('error');
            return;
        }

        try {
            setIsUploading(true);
            setMessage('');
            setMessageType('');

            const result = await uploadFile(selectedFile, description);

            setMessage('Your file has been uploaded successfully!');
            setMessageType('success');

            console.log('Upload response:', result);

            await onUploadSuccess?.();

            setSelectedFile(null);
            setDescription('');

            if (fileInputRef.current) {
                fileInputRef.current.value = '';
            }

        } catch (error) {
            setMessage(error.message || 'File upload failed.');
            setMessageType('error');
        } finally {
            setIsUploading(false);
        }
    };

    return (
        <section className="upload-section">

            {/* Drag and Drop Area */}
            <div
                className={`upload-dropzone ${isDragging ? 'dragging' : ''} ${
                    selectedFile ? 'has-file' : ''
                }`}
                onDragOver={handleDragOver}
                onDragLeave={handleDragLeave}
                onDrop={handleDrop}
                onClick={() => {
                    if (!isUploading) fileInputRef.current?.click();
                }}
                role="button"
                tabIndex={0}
                aria-label="Choose a file or drag and drop one here"
                onKeyDown={(event) => {
                    if (
                        (event.key === 'Enter' || event.key === ' ') &&
                        !isUploading
                    ) {
                        event.preventDefault();
                        fileInputRef.current?.click();
                    }
                }}
            >
                <input
                    type="file"
                    ref={fileInputRef}
                    onChange={handleFileChange}
                    accept={ALLOWED_EXTENSIONS.join(',')}
                    hidden
                    disabled={isUploading}
                />

                <div className="upload-cloud-icon">
                    <span>↑</span>
                </div>

                <h3>
                    {isDragging
                        ? 'Drop your file here'
                        : 'Drag and drop your file here'}
                </h3>

                <p>or browse files from your computer</p>

                <button
                    type="button"
                    className="browse-file-button"
                    onClick={(event) => {
                        event.stopPropagation();
                        fileInputRef.current?.click();
                    }}
                    disabled={isUploading}
                >
                    <span>＋</span> Browse Files
                </button>

                <div className="upload-format-note">
                    <span>PDF</span>
                    <span>DOCX</span>
                    <span>XLSX</span>
                    <span>CSV</span>
                    <span>Images</span>
                    <span>ZIP</span>
                </div>

                <small>Maximum file size: 10 MB · One file at a time</small>
            </div>

            {/* Selected File Preview */}
            {selectedFile && (
                <div className="selected-upload-file">
                    <div className="selected-upload-icon">
                        <span>FILE</span>
                    </div>

                    <div className="selected-upload-details">
                        <strong>{selectedFile.name}</strong>
                        <span>
                            {getFileExtension(selectedFile.name).toUpperCase().replace('.', '')}
                            {' · '}
                            {formatFileSize(selectedFile.size)}
                        </span>
                    </div>

                    <button
                        type="button"
                        className="remove-upload-file"
                        onClick={removeSelectedFile}
                        disabled={isUploading}
                        aria-label="Remove selected file"
                    >
                        ×
                    </button>
                </div>
            )}

            {/* Description */}
            <div className="upload-description">
                <label htmlFor="file-description">
                    File Description <span>(Optional)</span>
                </label>

                <input
                    id="file-description"
                    type="text"
                    placeholder="e.g. Project documentation, monthly report..."
                    value={description}
                    onChange={(event) => setDescription(event.target.value)}
                    disabled={isUploading}
                    maxLength={500}
                />
            </div>

            {/* Upload Button */}
            <button
                type="button"
                className="upload-button"
                onClick={handleUpload}
                disabled={!selectedFile || isUploading}
            >
                {isUploading ? (
                    <>
                        <span className="upload-spinner"></span>
                        Uploading your file...
                    </>
                ) : (
                    <>
                        <span>↑</span>
                        Upload File
                    </>
                )}
            </button>

            {/* Feedback */}
            {message && (
                <div className={`upload-feedback ${messageType}`}>
                    <span>{messageType === 'success' ? '✓' : '!'}</span>
                    {message}
                </div>
            )}

        </section>
    );
}

export default FileUpload;
