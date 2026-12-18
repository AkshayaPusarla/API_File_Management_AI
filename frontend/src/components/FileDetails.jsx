
import { useState, useEffect } from 'react';

import './FileDetails.css';

import {
    downloadFile,
    updateFile,
    deleteFile
} from '../services/fileService';

function FileDetails({ file, onUpdateSuccess }) {
    const [isEditing, setIsEditing] = useState(false);
    const [description, setDescription] = useState(
        file.description || ''
    );
    const [saving, setSaving] = useState(false);
    const [downloading, setDownloading] = useState(false);
    const [deleting, setDeleting] = useState(false);
    const [error, setError] = useState('');

    const filename =
        file.original_filename || file.filename || 'Unnamed file';

    const fileSize = ((file.file_size || 0) / 1024).toFixed(2);

    const fileType = filename.includes('.')
        ? filename.split('.').pop().toUpperCase()
        : 'FILE';

    // Sync description when the file data is refreshed.
    useEffect(() => {
        setDescription(file.description || '');
    }, [file.description]);

    // Download file
    const handleDownload = async (event) => {
        event.stopPropagation();

        try {
            setDownloading(true);
            setError('');

            const blob = await downloadFile(file.id);
            const url = window.URL.createObjectURL(blob);

            const link = document.createElement('a');
            link.href = url;
            link.download = filename;

            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);

            window.setTimeout(
                () => window.URL.revokeObjectURL(url),
                1000
            );

        } catch (error) {
            console.error('Download error:', error);
            setError('Unable to download this file.');
        } finally {
            setDownloading(false);
        }
    };

    // Update description
    const handleUpdate = async (event) => {
        event.stopPropagation();

        if (saving) return;

        try {
            setSaving(true);
            setError('');

            await updateFile(file.id, description.trim());

            setIsEditing(false);

            if (onUpdateSuccess) {
                await onUpdateSuccess();
            }

        } catch (error) {
            console.error('Update error:', error);
            setError(error.message || 'Unable to update description.');
        } finally {
            setSaving(false);
        }
    };

    // Cancel description editing
    const handleCancel = (event) => {
        event.stopPropagation();

        setDescription(file.description || '');
        setIsEditing(false);
        setError('');
    };

    // Delete file
    const handleDelete = async (event) => {
        event.stopPropagation();

        const confirmed = window.confirm(
            `Are you sure you want to delete ${filename}?`
        );

        if (!confirmed) return;

        try {
            setDeleting(true);
            setError('');

            await deleteFile(file.id);

            if (onUpdateSuccess) {
                await onUpdateSuccess();
            }

        } catch (error) {
            console.error('Delete error:', error);
            setError(error.message || 'Unable to delete file.');
        } finally {
            setDeleting(false);
        }
    };

    return (
        <div className="file-card">

            {/* File information */}
            <div className="file-info">

                <h4 className="file-name" title={filename}>
                    {filename}
                </h4>

                <p className="file-meta">
                    {fileType}
                    <span>·</span>
                    {fileSize} KB
                </p>

                {/* Description editor */}
                {isEditing ? (

                    <div className="description-editor">

                        <label className="description-label">
                            File description
                        </label>

                        <textarea
                            className="description-input"
                            value={description}
                            onChange={(event) =>
                                setDescription(event.target.value)
                            }
                            placeholder="Add a description for this file..."
                            rows={3}
                            autoFocus
                            disabled={saving}
                            onClick={(event) => event.stopPropagation()}
                        />

                        <div className="description-actions">

                            <button
                                type="button"
                                className="description-save-btn"
                                onClick={handleUpdate}
                                disabled={saving}
                            >
                                {saving ? 'Saving...' : 'Save changes'}
                            </button>

                            <button
                                type="button"
                                className="description-cancel-btn"
                                onClick={handleCancel}
                                disabled={saving}
                            >
                                Cancel
                            </button>

                        </div>

                    </div>

                ) : (

                    <div className="file-description-row">

                        <p className="file-description">
                            {file.description?.trim()
                                ? file.description
                                : 'No description available'}
                        </p>

                    </div>

                )}

                {error && (
                    <p className="file-action-error">
                        {error}
                    </p>
                )}

            </div>

            {/* File management actions */}
            <div className="file-actions">

                <button
                    type="button"
                    className="file-action-btn"
                    title="Download"
                    onClick={handleDownload}
                    disabled={downloading || deleting}
                >
                    {downloading ? '...' : '↓'}
                </button>

                <button
                    type="button"
                    className="file-action-btn"
                    title="Edit description"
                    onClick={(event) => {
                        event.stopPropagation();
                        setDescription(file.description || '');
                        setIsEditing(true);
                        setError('');
                    }}
                    disabled={deleting}
                >
                    ✎
                </button>

                <button
                    type="button"
                    className="file-action-btn delete-action-btn"
                    title="Delete file"
                    onClick={handleDelete}
                    disabled={deleting || downloading}
                >
                    {deleting ? '...' : '🗑'}
                </button>

            </div>

        </div>
    );
}

export default FileDetails;
