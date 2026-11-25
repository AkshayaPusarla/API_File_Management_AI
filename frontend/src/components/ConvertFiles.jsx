
import { useEffect, useMemo, useState } from 'react';
import {
    convertFile,
    downloadFileToDevice
} from '../services/fileService';
import './ConvertFiles.css';

const CONVERSION_OPTIONS = {
    pdf: ['docx', 'png', 'jpg', 'txt'],
    docx: ['pdf', 'txt'],
    xlsx: ['csv', 'pdf'],
    csv: ['xlsx'],
    png: ['jpg', 'pdf'],
    jpg: ['png', 'pdf'],
    jpeg: ['png', 'pdf']
};

const FORMAT_LABELS = {
    pdf: 'PDF',
    docx: 'Word document (.docx)',
    xlsx: 'Excel workbook (.xlsx)',
    csv: 'CSV (.csv)',
    txt: 'Text file (.txt)',
    png: 'PNG image',
    jpg: 'JPG image'
};

const getExtension = (filename = '') => {
    const parts = filename.toLowerCase().split('.');
    return parts.length > 1 ? parts.pop() : '';
};

const getFileName = (file) =>
    file?.original_filename || file?.filename || 'Untitled file';

const formatSize = (bytes = 0) => {
    if (!bytes) return 'Size unavailable';
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
};

function ConvertFiles({ files = [], onConversionSuccess }) {
    const [selectedFileId, setSelectedFileId] = useState('');
    const [targetFormat, setTargetFormat] = useState('');
    const [converting, setConverting] = useState(false);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');
    const [convertedFiles, setConvertedFiles] = useState([]);

    // Show ALL uploaded files in the dropdown.
    const allFiles = useMemo(() => files || [], [files]);

    const selectedFile = allFiles.find(
        (file) => String(file.id) === String(selectedFileId)
    );

    const sourceExtension = selectedFile
        ? getExtension(getFileName(selectedFile))
        : '';

    const availableFormats = sourceExtension
        ? CONVERSION_OPTIONS[sourceExtension] || []
        : [];

    const isSupported = availableFormats.length > 0;

    // Update output formats whenever the selected file changes.
    useEffect(() => {
        setTargetFormat(availableFormats[0] || '');
        setError('');
        setSuccess('');
        setConvertedFiles([]);
    }, [selectedFileId]); // eslint-disable-line react-hooks/exhaustive-deps

    const handleFileChange = (event) => {
        setSelectedFileId(event.target.value);
        setTargetFormat('');
        setError('');
        setSuccess('');
        setConvertedFiles([]);
    };

    const handleConvert = async () => {
        if (!selectedFile || !targetFormat || !isSupported || converting) {
            return;
        }

        setConverting(true);
        setError('');
        setSuccess('');
        setConvertedFiles([]);

        try {
            const result = await convertFile(
                selectedFile.id,
                targetFormat
            );

            if (
                !result?.success ||
                !Array.isArray(result.converted_files)
            ) {
                throw new Error(
                    result?.message || 'File conversion failed.'
                );
            }

            setConvertedFiles(result.converted_files);
            setSuccess(
                result.message || 'Conversion completed successfully.'
            );

            if (onConversionSuccess) {
                await onConversionSuccess();
            }
        } catch (err) {
            setError(err.message || 'Unable to convert this file.');
        } finally {
            setConverting(false);
        }
    };

    const handleDownload = async (file) => {
        try {
            await downloadFileToDevice(
                file.id,
                file.original_filename || 'converted-file'
            );
        } catch (err) {
            setError(
                err.message || 'Unable to download the converted file.'
            );
        }
    };

    return (
        <section className="convert-page">

            {/* Page Header */}
            <div className="convert-intro">
                <div>
                    <span className="convert-eyebrow">FILE TOOLS</span>
                    <h2>Convert your files</h2>
                    <p>
                        Select any uploaded file and convert it into
                        another supported format.
                    </p>
                </div>

                <div className="convert-hero-icon">⇄</div>
            </div>

            {/* Conversion Workspace */}
            <div className="convert-workspace">

                {/* Step 1: Select File */}
                <div className="convert-step-heading">
                    <span>01</span>
                    <div>
                        <h3>Select a file</h3>
                        <p>
                            Choose a file from your uploaded files.
                        </p>
                    </div>
                </div>

                {allFiles.length === 0 ? (
                    <div className="convert-empty">
                        <div>▤</div>
                        <h3>No files available</h3>
                        <p>
                            Upload files first to start converting.
                        </p>
                    </div>
                ) : (
                    <>
                        <label className="convert-field">
                            <span>Select file</span>

                            <select
                                value={selectedFileId}
                                onChange={handleFileChange}
                                disabled={converting}
                            >
                                <option value="">
                                    -- Select a file --
                                </option>

                                {allFiles.map((file) => (
                                    <option
                                        key={file.id}
                                        value={String(file.id)}
                                    >
                                        {getFileName(file)}
                                    </option>
                                ))}
                            </select>
                        </label>

                        {/* Selected File Details */}
                        {selectedFile && (
                            <div className="convert-source-card">
                                <div className="convert-file-icon">
                                    {sourceExtension.toUpperCase().slice(0, 4)}
                                </div>

                                <div className="convert-source-details">
                                    <strong>
                                        {getFileName(selectedFile)}
                                    </strong>

                                    <span>
                                        {formatSize(selectedFile.file_size)}
                                        {' · '}
                                        {sourceExtension.toUpperCase()} file
                                    </span>
                                </div>

                                <span className="convert-ready">
                                    Selected
                                </span>
                            </div>
                        )}

                        {/* Unsupported Format Message */}
                        {selectedFile && !isSupported && (
                            <div className="convert-feedback convert-error">
                                Conversion is not currently supported for
                                this file format.
                            </div>
                        )}

                        {/* Step 2: Select Output Format */}
                        {selectedFile && isSupported && (
                            <>
                                <div className="convert-step-heading convert-output-heading">
                                    <span>02</span>
                                    <div>
                                        <h3>Choose output format</h3>
                                        <p>
                                            Select the format you want to
                                            convert your file into.
                                        </p>
                                    </div>
                                </div>

                                <label className="convert-field">
                                    <span>Convert to</span>

                                    <select
                                        value={targetFormat}
                                        onChange={(event) =>
                                            setTargetFormat(event.target.value)
                                        }
                                        disabled={converting}
                                    >
                                        {availableFormats.map((format) => (
                                            <option
                                                key={format}
                                                value={format}
                                            >
                                                {FORMAT_LABELS[format] ||
                                                    format.toUpperCase()}
                                            </option>
                                        ))}
                                    </select>
                                </label>

                                <div className="convert-action-row">
                                    <p>
                                        Your original file will remain unchanged.
                                    </p>

                                    <button
                                        type="button"
                                        onClick={handleConvert}
                                        disabled={!targetFormat || converting}
                                    >
                                        {converting
                                            ? 'Converting...'
                                            : '⇄ Convert file'}
                                    </button>
                                </div>
                            </>
                        )}
                    </>
                )}
            </div>

            {/* Feedback */}
            {error && (
                <div className="convert-feedback convert-error">
                    {error}
                </div>
            )}

            {success && (
                <div className="convert-feedback convert-success">
                    ✓ {success}
                </div>
            )}

            {/* Converted Files */}
            {convertedFiles.length > 0 && (
                <div className="convert-results">
                    <div className="convert-results-heading">
                        <div>
                            <h3>Converted files</h3>
                            <p>
                                {convertedFiles.length} output file(s)
                                saved to your library.
                            </p>
                        </div>

                        <span>{convertedFiles.length} ready</span>
                    </div>

                    {convertedFiles.map((file) => (
                        <div
                            className="convert-result-item"
                            key={file.id}
                        >
                            <div className="convert-result-icon">
                                {getExtension(file.original_filename)
                                    .toUpperCase()
                                    .slice(0, 4)}
                            </div>

                            <div className="convert-result-details">
                                <strong>
                                    {file.original_filename}
                                </strong>
                                <span>{formatSize(file.file_size)}</span>
                            </div>

                            <button
                                type="button"
                                onClick={() => handleDownload(file)}
                            >
                                ↓ Download
                            </button>
                        </div>
                    ))}
                </div>
            )}

            {/* Supported Formats */}
            <div className="convert-supported">
                <h3>Supported conversions</h3>

                <div className="convert-format-grid">
                    <div>
                        <strong>PDF</strong>
                        <span>Word · PNG · JPG · TXT</span>
                    </div>

                    <div>
                        <strong>Word</strong>
                        <span>PDF · TXT</span>
                    </div>

                    <div>
                        <strong>Excel</strong>
                        <span>CSV · PDF</span>
                    </div>

                    <div>
                        <strong>CSV</strong>
                        <span>Excel</span>
                    </div>

                    <div>
                        <strong>Images</strong>
                        <span>PNG · JPG · PDF</span>
                    </div>
                </div>
            </div>

        </section>
    );
}

export default ConvertFiles;
