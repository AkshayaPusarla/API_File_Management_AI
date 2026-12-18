import './FileUpload.css';

import { useRef, useState } from "react";
import { uploadFiles } from "../services/fileService";

const MAX_FILE_SIZE = 10 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [
    ".pdf", ".doc", ".docx", ".rtf",
    ".xlsx", ".xls", ".xlsm", ".csv",
    ".txt", ".text", ".md", ".rst",
    ".zip", ".jpg", ".jpeg", ".png",
    ".gif", ".webp"
];

const getFileKey = (file) =>
    `${file.name}:${file.size}:${file.lastModified}`;

const formatFileSize = (bytes) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024)
        return `${(bytes / 1024).toFixed(1)} KB`;

    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
};

function FileUpload({ onUploadSuccess }) {
    const inputRef = useRef(null);

    const [selectedFiles, setSelectedFiles] = useState([]);
    const [descriptions, setDescriptions] = useState({});
    const [message, setMessage] = useState("");
    const [messageType, setMessageType] = useState("info");
    const [isUploading, setIsUploading] = useState(false);
    const [isDragging, setIsDragging] = useState(false);

    // Add selected files
    const addFiles = (incomingFiles) => {
        const accepted = [];
        const rejected = [];

        Array.from(incomingFiles || []).forEach((file) => {
            const extension =
                `.${file.name.split(".").pop().toLowerCase()}`;

            if (!ALLOWED_EXTENSIONS.includes(extension)) {
                rejected.push(`${file.name}: unsupported file type`);
            } else if (file.size > MAX_FILE_SIZE) {
                rejected.push(`${file.name}: exceeds the 10 MB limit`);
            } else {
                accepted.push(file);
            }
        });

        setSelectedFiles((current) => {
            const known = new Set(current.map(getFileKey));

            const uniqueIncoming = accepted.filter(
                (file) => !known.has(getFileKey(file))
            );

            return [...current, ...uniqueIncoming];
        });

        setDescriptions((current) => {
            const updated = { ...current };

            accepted.forEach((file) => {
                const key = getFileKey(file);

                if (!(key in updated)) {
                    updated[key] = "";
                }
            });

            return updated;
        });

        if (rejected.length) {
            setMessage(rejected.join("; "));
            setMessageType("error");
        } else if (accepted.length) {
            setMessage(
                `${accepted.length} file(s) added to the upload queue.`
            );
            setMessageType("success");
        }
    };

    // Update individual description
    const updateDescription = (file, value) => {
        const key = getFileKey(file);

        setDescriptions((current) => ({
            ...current,
            [key]: value
        }));
    };

    // Remove individual file
    const removeFile = (file) => {
        const key = getFileKey(file);

        setSelectedFiles((current) =>
            current.filter((item) => getFileKey(item) !== key)
        );

        setDescriptions((current) => {
            const updated = { ...current };
            delete updated[key];
            return updated;
        });
    };

    // Clear upload queue
    const clearAll = () => {
        setSelectedFiles([]);
        setDescriptions({});
        setMessage("");
    };

    // Upload files with individual descriptions
    const handleUpload = async () => {
        if (!selectedFiles.length || isUploading) return;

        setIsUploading(true);
        setMessage("");

        try {
            const fileDescriptions = selectedFiles.map(
                (file) => descriptions[getFileKey(file)] || ""
            );

            const result = await uploadFiles(
                selectedFiles,
                fileDescriptions
            );

            const failures = result.failed_files || [];

            const failureKeys = new Set(
                failures.map((item) => item.filename)
            );

            const details = failures.length
                ? ` Failed: ${failures.map(
                    (item) => `${item.filename}: ${item.error}`
                ).join("; ")}`
                : "";

            setMessage(
                `${result.message || "Upload completed."}${details}`
            );

            setMessageType(
                failures.length ? "error" : "success"
            );

            if ((result.uploaded_count || 0) > 0) {
                const failedFiles = selectedFiles.filter(
                    (file) => failureKeys.has(file.name)
                );

                setSelectedFiles(failedFiles);

                if (onUploadSuccess) {
                    await onUploadSuccess();
                }
            }

        } catch (error) {
            setMessage(
                error.message || "Upload failed. Please try again."
            );
            setMessageType("error");

        } finally {
            setIsUploading(false);
        }
    };

    return (
        <section className="upload-section file-upload-container">

            {/* Upload dropzone */}
            <div
                className={`upload-dropzone ${
                    isDragging ? "dragging" : ""
                }`}
                onDragOver={(event) => {
                    event.preventDefault();
                    setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(event) => {
                    event.preventDefault();
                    setIsDragging(false);
                    addFiles(event.dataTransfer.files);
                }}
            >
                <div className="upload-cloud-icon">
                    <span>↑</span>
                </div>

                <h3>Drag and drop your files here</h3>

                <p>Upload multiple documents in one go</p>

                <input
                    ref={inputRef}
                    type="file"
                    multiple
                    hidden
                    accept={ALLOWED_EXTENSIONS.join(",")}
                    onChange={(event) => {
                        addFiles(event.target.files);
                        event.target.value = "";
                    }}
                />

                <button
                    type="button"
                    className="browse-file-button"
                    onClick={() => inputRef.current?.click()}
                    disabled={isUploading}
                >
                    Browse files
                </button>

                <small>
                    Maximum 10 MB per file · PDF, Word, Excel,
                    images, text and ZIP
                </small>
            </div>

            {/* Selected files */}
            {selectedFiles.length > 0 && (
                <div className="batch-selected-files">

                    <div className="batch-selected-header">
                        <div>
                            <strong>
                                {selectedFiles.length} file(s) ready to upload
                            </strong>
                            <p>
                                Add a separate description for each file.
                            </p>
                        </div>

                        <button
                            type="button"
                            onClick={clearAll}
                            disabled={isUploading}
                        >
                            Clear all
                        </button>
                    </div>

                    <div className="batch-selected-list">

                        {selectedFiles.map((file, index) => (
                            <div
                                className="batch-selected-item"
                                key={getFileKey(file)}
                            >
                                <div className="batch-file-top">
                                    <span className="batch-file-index">
                                        {index + 1}
                                    </span>

                                    <span
                                        className="batch-file-name"
                                        title={file.name}
                                    >
                                        {file.name}
                                    </span>

                                    <small>
                                        {formatFileSize(file.size)}
                                    </small>

                                    <button
                                        type="button"
                                        disabled={isUploading}
                                        onClick={() => removeFile(file)}
                                    >
                                        Remove
                                    </button>
                                </div>

                                <label className="individual-description">
                                    Description (optional)

                                    <textarea
                                        value={
                                            descriptions[getFileKey(file)] || ""
                                        }
                                        onChange={(event) =>
                                            updateDescription(
                                                file,
                                                event.target.value
                                            )
                                        }
                                        placeholder={`Describe ${file.name}...`}
                                        rows={2}
                                        disabled={isUploading}
                                    />
                                </label>

                            </div>
                        ))}

                    </div>
                </div>
            )}

            {/* Upload button */}
            <button
                type="button"
                className="batch-upload-button"
                onClick={handleUpload}
                disabled={!selectedFiles.length || isUploading}
            >
                {isUploading
                    ? "Uploading files..."
                    : `Upload ${selectedFiles.length} file(s)`}
            </button>

            {/* Status message */}
            {message && (
                <p
                    className={`batch-upload-message ${messageType}`}
                    role="status"
                >
                    {message}
                </p>
            )}

        </section>
    );
}

export default FileUpload;
