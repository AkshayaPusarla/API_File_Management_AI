
import { useState } from 'react';
import { mergeFiles } from '../services/fileService';

function MergeFiles({ files, onMergeSuccess }) {
    const [selectedPdfIds, setSelectedPdfIds] = useState([]);
    const [merging, setMerging] = useState(false);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');

    const pdfFiles = files.filter((file) => {
        const filename = file.original_filename || file.filename || '';
        return filename.toLowerCase().endsWith('.pdf');
    });

    const toggleSelection = (fileId) => {
        setSelectedPdfIds((previousIds) =>
            previousIds.includes(fileId)
                ? previousIds.filter((id) => id !== fileId)
                : [...previousIds, fileId]
        );

        setError('');
        setSuccess('');
    };

    const handleMerge = async () => {
        if (selectedPdfIds.length < 2) {
            setError('Please select at least two PDF files.');
            return;
        }

        try {
            setMerging(true);
            setError('');
            setSuccess('');

            const result = await mergeFiles(selectedPdfIds);

            setSelectedPdfIds([]);
            setSuccess(
                `${result.original_filename} was created successfully!`
            );

            await onMergeSuccess?.();

        } catch (err) {
            setError(err.message || 'Unable to merge PDF files.');
        } finally {
            setMerging(false);
        }
    };

    return (
        <section className="merge-page">

            <div className="merge-page-heading">
                <div>
                    <h2>Merge PDF Documents</h2>
                    <p>
                        Combine multiple PDF documents into one file.
                        Your original files will remain unchanged.
                    </p>
                </div>
            </div>

            <div className="merge-instructions">
                <h3>How it works</h3>
                <p>
                    Select at least two PDF documents below. The files
                    will be merged in the order you select them.
                </p>
            </div>

            <div className="merge-selection-toolbar">
                <div>
                    <strong>Selected Documents</strong>
                    <p>{selectedPdfIds.length} PDF(s) selected</p>
                </div>

                <button
                    type="button"
                    onClick={handleMerge}
                    disabled={selectedPdfIds.length < 2 || merging}
                >
                    {merging ? 'Merging...' : 'Merge PDFs'}
                </button>
            </div>

            {error && (
                <div className="merge-message merge-error">
                    {error}
                </div>
            )}

            {success && (
                <div className="merge-message merge-success">
                    {success}
                </div>
            )}

            {pdfFiles.length > 0 ? (
                <div className="merge-file-list">

                    {pdfFiles.map((file) => {
                        const isSelected = selectedPdfIds.includes(file.id);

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
                                />

                                <div className="merge-file-icon">
                                    PDF
                                </div>

                                <div className="merge-file-info">
                                    <strong>
                                        {file.original_filename || file.filename}
                                    </strong>

                                    <span>
                                        {file.file_size
                                            ? `${(file.file_size / 1024).toFixed(2)} KB`
                                            : 'PDF document'}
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
                    <h3>No PDF documents found</h3>
                    <p>Upload PDF files from the All Files page to merge them.</p>
                </div>
            )}

        </section>
    );
}

export default MergeFiles;
