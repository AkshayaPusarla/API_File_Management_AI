
import { useEffect, useState } from "react";

import {
    getAllFiles,
    convertFile,
    downloadFileToDevice
} from "../services/fileService";

import "./ConversionWorkspace.css";

const CONVERSION_OPTIONS = {
    pdf: ["docx", "png", "jpg", "txt"],
    docx: ["pdf", "txt"],
    xlsx: ["csv", "pdf"],
    csv: ["xlsx"],
    png: ["jpg", "pdf"],
    jpg: ["png", "pdf"],
    jpeg: ["png", "pdf"]
};

function ConversionWorkspace({ onFilesChanged }) {
    const [files, setFiles] = useState([]);
    const [selectedFileId, setSelectedFileId] = useState("");
    const [targetFormat, setTargetFormat] = useState("");
    const [convertedFiles, setConvertedFiles] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");

    const loadFiles = async () => {
        try {
            const result = await getAllFiles();
            setFiles(result);
        } catch (err) {
            setError(err.message || "Unable to load files.");
        }
    };

    useEffect(() => {
        loadFiles();
    }, []);

    const selectedFile = files.find(
        (file) => String(file.id) === selectedFileId
    );

    const sourceExtension = selectedFile
        ? selectedFile.original_filename
              .split(".")
              .pop()
              .toLowerCase()
        : "";

    const availableFormats =
        CONVERSION_OPTIONS[sourceExtension] || [];

    const handleFileChange = (event) => {
        setSelectedFileId(event.target.value);
        setTargetFormat("");
        setConvertedFiles([]);
        setError("");
        setSuccess("");
    };

    const handleConvert = async () => {
        if (!selectedFileId || !targetFormat || loading) {
            return;
        }

        setLoading(true);
        setError("");
        setSuccess("");
        setConvertedFiles([]);

        try {
            const result = await convertFile(
                selectedFileId,
                targetFormat
            );

            setConvertedFiles(result.converted_files || []);
            setSuccess(result.message || "Conversion completed.");

            await loadFiles();

            if (onFilesChanged) {
                await onFilesChanged();
            }
        } catch (err) {
            setError(err.message || "Conversion failed.");
        } finally {
            setLoading(false);
        }
    };

    const handleDownload = async (file) => {
        try {
            await downloadFileToDevice(
                file.id,
                file.original_filename
            );
        } catch (err) {
            setError(err.message || "Unable to download file.");
        }
    };

    return (
        <section className="conversion-workspace">

            <div className="conversion-header">
                <div>
                    <h2>File Conversion</h2>
                    <p>
                        Convert your documents and images into
                        different formats.
                    </p>
                </div>

                <div className="conversion-header-icon">
                    ⇄
                </div>
            </div>

            <div className="conversion-card">

                <div className="conversion-section-heading">
                    <span>01</span>
                    <div>
                        <h3>Select source file</h3>
                        <p>Choose a file from your library.</p>
                    </div>
                </div>

                <select
                    value={selectedFileId}
                    onChange={handleFileChange}
                    disabled={loading}
                >
                    <option value="">Select a file</option>

                    {files.map((file) => (
                        <option
                            key={file.id}
                            value={file.id}
                        >
                            {file.original_filename}
                        </option>
                    ))}
                </select>

                {selectedFile && (
                    <div className="conversion-file-info">
                        <div className="conversion-file-icon">
                            {sourceExtension.toUpperCase()}
                        </div>

                        <div>
                            <strong>
                                {selectedFile.original_filename}
                            </strong>
                            <p>
                                {(selectedFile.file_size / 1024).toFixed(2)}
                                {" KB"}
                            </p>
                        </div>
                    </div>
                )}

                <div className="conversion-section-heading">
                    <span>02</span>
                    <div>
                        <h3>Choose output format</h3>
                        <p>Select the format you want.</p>
                    </div>
                </div>

                <select
                    value={targetFormat}
                    onChange={(event) =>
                        setTargetFormat(event.target.value)
                    }
                    disabled={!selectedFile || loading}
                >
                    <option value="">Select target format</option>

                    {availableFormats.map((format) => (
                        <option key={format} value={format}>
                            {format.toUpperCase()}
                        </option>
                    ))}
                </select>

                {selectedFile && availableFormats.length === 0 && (
                    <p className="conversion-hint">
                        Conversion is not currently supported
                        for this source format.
                    </p>
                )}

                <button
                    className="conversion-submit-button"
                    type="button"
                    onClick={handleConvert}
                    disabled={
                        !selectedFileId ||
                        !targetFormat ||
                        loading
                    }
                >
                    {loading ? "Converting..." : "Convert File"}
                    {!loading && <span> →</span>}
                </button>

                {error && (
                    <p className="conversion-error">{error}</p>
                )}

                {success && (
                    <p className="conversion-success">{success}</p>
                )}
            </div>

            {convertedFiles.length > 0 && (
                <div className="converted-files-card">
                    <h3>Converted Files</h3>

                    {convertedFiles.map((file) => (
                        <div
                            className="converted-file-item"
                            key={file.id}
                        >
                            <div>
                                <strong>
                                    {file.original_filename}
                                </strong>
                                <p>
                                    {(file.file_size / 1024).toFixed(2)}
                                    {" KB"}
                                </p>
                            </div>

                            <button
                                type="button"
                                onClick={() => handleDownload(file)}
                            >
                                Download
                            </button>
                        </div>
                    ))}
                </div>
            )}
        </section>
    );
}

export default ConversionWorkspace;
