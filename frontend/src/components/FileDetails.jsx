
import { useState } from 'react';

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

    const filename = file.original_filename || file.filename || 'Unnamed file';

    const fileSize = ((file.file_size || 0) / 1024).toFixed(2);

    const fileType = filename.includes('.')
        ? filename.split('.').pop().toUpperCase()
        : 'FILE';

    // Download file
    const handleDownload = async (event) => {
        event.stopPropagation();

        try {
            const blob = await downloadFile(file.id);
            const url = window.URL.createObjectURL(blob);

            const link = document.createElement('a');
            link.href = url;
            link.download = filename;

            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);

            window.URL.revokeObjectURL(url);
        } catch (error) {
            console.error('Download error:', error);
            alert('Unable to download file');
        }
    };

    // Update file description
    const handleUpdate = async (event) => {
        event.stopPropagation();

        try {
            await updateFile(file.id, description);

            setIsEditing(false);
            await onUpdateSuccess();
        } catch (error) {
            console.error('Update error:', error);
            alert(error.message);
        }
    };

    // Delete file
    const handleDelete = async (event) => {
        event.stopPropagation();

        const confirmed = window.confirm(
            `Are you sure you want to delete ${filename}?`
        );

        if (!confirmed) return;

        try {
            await deleteFile(file.id);

            alert('File deleted successfully!');
            await onUpdateSuccess();
        } catch (error) {
            console.error('Delete error:', error);
            alert(error.message);
        }
    };

    return (
        <div className="file-card">

            {/* File information */}
            <div>
                <h4>{filename}</h4>

                <p>{fileType} · {fileSize} KB</p>

                {isEditing ? (
                    <div onClick={(event) => event.stopPropagation()}>
                        <input
                            type="text"
                            value={description}
                            onChange={(event) =>
                                setDescription(event.target.value)
                            }
                            placeholder="Enter description"
                        />

                        <button onClick={handleUpdate}>
                            Save
                        </button>

                        <button
                            onClick={(event) => {
                                event.stopPropagation();
                                setDescription(file.description || '');
                                setIsEditing(false);
                            }}
                        >
                            Cancel
                        </button>
                    </div>
                ) : (
                    <p>{file.description || 'No description'}</p>
                )}
            </div>

            {/* File management actions */}
            <div
                className="file-actions"
                onClick={(event) => event.stopPropagation()}
            >
                <button
                    title="Download"
                    onClick={handleDownload}
                >
                    ↓
                </button>

                <button
                    title="Edit"
                    onClick={() => {
                        setDescription(file.description || '');
                        setIsEditing(true);
                    }}
                >
                    ✎
                </button>

                <button
                    title="Delete"
                    onClick={handleDelete}
                >
                    🗑
                </button>
            </div>

        </div>
    );
}

export default FileDetails;
