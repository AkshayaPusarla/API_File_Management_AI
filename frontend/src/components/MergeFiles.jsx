import { useMemo, useState } from 'react';
import { mergeFiles } from '../services/fileService';
import './MergeFiles.css';

const MERGE_FORMATS = [
    {
        id: 'pdf',
        label: 'PDF',
        extension: '.pdf',
        title: 'Merge PDF Documents',
        description: 'Combine multiple PDF documents into one PDF file.'
    },
    {
        id: 'docx',
        label: 'Word',
        extension: '.docx',
        title: 'Merge Word Documents',
        description: 'Combine multiple Word documents into one DOCX file.'
    },
    {
        id: 'xlsx',
        label: 'Excel',
        extension: '.xlsx',
        title: 'Merge Excel Workbooks',
        description: 'Combine worksheets from multiple Excel workbooks into one XLSX file.'
    }
];

function getFilename(file) {
    return file.original_filename || file.filename || '';
}

function MergeFiles({ files = [], onMergeSuccess }) {
    const [selectedFormat, setSelectedFormat] = useState('pdf');
    const [selectedFileIds, setSelectedFileIds] = useState([]);
    const [merging, setMerging] = useState(false);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');

    const activeFormat = MERGE_FORMATS.find(
        (format) => format.id === selectedFormat
    );

    const matchingFiles = useMemo(() => {
        return files.filter((file) =>
            getFilename(file).toLowerCase().endsWith(activeFormat.extension)
        );
    }, [files, activeFormat.extension]);

    const handleFormatChange = (formatId) => {
        setSelectedFormat(formatId);
        setSelectedFileIds([]);
        setError('');
        setSuccess('');
    };

    const toggleSelection = (fileId) => {
        setSelectedFileIds((previousIds) =>
            previousIds.includes(fileId)
                ? previousIds.filter((id) => id !== fileId)
                : [...previousIds, fileId]
        );
        setError('');
        setSuccess('');
    };

    const handleMerge = async () => {
        if (selectedFileIds.length < 2) {
            setError(`Please select at least two ${activeFormat.label} files.`);
            return;
        }

        try {
            setMerging(true);
            setError('');
            setSuccess('');

            const result = await mergeFiles(selectedFileIds);

            setSelectedFileIds([]);
            setSuccess(
                `${result.original_filename || 'Merged file'} was created successfully!`
            );

            await onMergeSuccess?.();
        } catch (err) {
            setError(err.message || `Unable to merge ${activeFormat.label} files.`);
        } finally {
            setMerging(false);
        }
    };

    return (
        <section className="merge-page">
            <div className="merge-page-heading">
                <div>
                    <h2>Merge Files</h2>
                    <p>
                        Combine multiple files of the same format into one file.
                        Your original files will remain unchanged.
                    </p>
                </div>
            </div>

            <div className="merge-format-selector">
                <div className="merge-section-heading">
                    <div>
                        <h3>Choose file type</h3>
                        <p>Select the format you want to combine</p>
                    </div>
                    <span className="merge-format-count">3 formats</span>
                </div>
                <div className="merge-format-options">
                    {MERGE_FORMATS.map((format) => (
                        <button
                            key={format.id}
                            type="button"
                            className={`merge-format-option merge-format-${format.id} ${
                                selectedFormat === format.id ? 'active' : ''
                            }`}
                            onClick={() => handleFormatChange(format.id)}
                            disabled={merging}
                        >
                            <span className="merge-format-mark" aria-hidden="true">
                                {format.label === 'Word' ? 'W' : format.label === 'Excel' ? 'X' : 'P'}
                            </span>
                            <span className="merge-format-copy">
                                <strong>{format.label}</strong>
                                <small>{format.extension.toUpperCase()} files</small>
                            </span>
                            {selectedFormat === format.id && (
                                <span className="merge-format-check" aria-label="Selected">✓</span>
                            )}
                        </button>
                    ))}
                </div>
            </div>

            <div className="merge-instructions">
                <h3>{activeFormat.title}</h3>
                <p>{activeFormat.description}</p>
                <p className="merge-instructions-hint">
                    Select at least two files. They will be merged in the
                    order you select them. Your original files will remain unchanged.
                </p>
            </div>

            <div className="merge-selection-toolbar">
                <div>
                    <strong>Available {activeFormat.label} files</strong>
                    <p>
                        {selectedFileIds.length} selected · {matchingFiles.length} available
                    </p>
                </div>

                <button
                    type="button"
                    onClick={handleMerge}
                    disabled={selectedFileIds.length < 2 || merging}
                >
                    {merging ? 'Merging...' : `Merge ${activeFormat.label} Files`}
                </button>
            </div>

            {error && (
                <div className="merge-message merge-error" role="alert">
                    {error}
                </div>
            )}

            {success && (
                <div className="merge-message merge-success" role="status">
                    {success}
                </div>
            )}

            {matchingFiles.length > 0 ? (
                <div className="merge-file-list">
                    {matchingFiles.map((file) => {
                        const isSelected = selectedFileIds.includes(file.id);
                        const filename = getFilename(file);

                        return (
                            <label
                                key={file.id}
                                className={`merge-file-card ${
                                    isSelected ? 'merge-file-selected' : ''
                                }`}
                            >
                                <input
                                    type="checkbox"
                                    checked={isSelected}
                                    onChange={() => toggleSelection(file.id)}
                                    disabled={merging}
                                />

                                <div className={`merge-file-icon merge-file-icon-${selectedFormat}`}>
                                    <span>{activeFormat.label === 'Word' ? 'W' : activeFormat.label === 'Excel' ? 'X' : 'P'}</span>
                                    <small>{activeFormat.label.toUpperCase()}</small>
                                </div>

                                <div className="merge-file-info">
                                    <strong>{filename}</strong>
                                    <span>
                                        {file.file_size
                                            ? `${(file.file_size / 1024).toFixed(2)} KB`
                                            : `${activeFormat.label} document`}
                                    </span>
                                    {file.description && (
                                        <span>{file.description}</span>
                                    )}
                                </div>

                                <span className="merge-selection-status">
                                    {isSelected ? 'Selected' : 'Select'}
                                </span>
                            </label>
                        );
                    })}
                </div>
            ) : (
                <div className="empty-files-state">
                    <h3>No {activeFormat.label} files found</h3>
                    <p>
                        Upload {activeFormat.label} files from the All Files page
                        to merge them.
                    </p>
                </div>
            )}
        </section>
    );
}

export default MergeFiles;