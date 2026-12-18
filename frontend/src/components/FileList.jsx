import { useState, useEffect } from 'react';
import FileDetails from './FileDetails';

import './FileList.css';

import './FileUpload.css';


const FILE_CATEGORIES = {
    'All Files': [],
    'PDF Documents': ['.pdf'],
    'Word Documents': ['.doc', '.docx', '.rtf'],
    'Excel & Spreadsheets': ['.xlsx', '.xls', '.xlsm', '.csv'],
    'Images': ['.jpg', '.jpeg', '.png', '.gif', '.webp'],
    'Text Documents': ['.txt', '.text', '.md', '.rst'],
    'Archives': ['.zip']
};

function getFileExtension(file) {
    const filename = file.original_filename || file.filename || '';
    const lastDot = filename.lastIndexOf('.');

    return lastDot >= 0
        ? filename.substring(lastDot).toLowerCase()
        : '';
}

function FileList({
    files = [],
    onUpdateSuccess,
    selectedFile,
    onSelectFile,
    selectedCategory = 'All Files',
    onCategoryChange
}) {
    const [localCategory, setLocalCategory] = useState('All Files');

    const activeCategory = onCategoryChange
        ? selectedCategory
        : localCategory;

    useEffect(() => {
        if (!Object.prototype.hasOwnProperty.call(FILE_CATEGORIES, activeCategory)) {
            if (onCategoryChange) {
                onCategoryChange('All Files');
            } else {
                setLocalCategory('All Files');
            }
        }
    }, [activeCategory, onCategoryChange]);

    const allowedExtensions = FILE_CATEGORIES[activeCategory] || [];

    // Calculate numbers BEFORE filtering. Therefore a file keeps the same
    // number in every category and in the AI assistant's complete library list.
    const fileNumberById = new Map(
        files.map((file, index) => [String(file.id), index + 1])
    );

    const filteredFiles = files.filter((file) => {
        if (activeCategory === 'All Files') return true;
        return allowedExtensions.includes(getFileExtension(file));
    });

    const handleCategoryChange = (event) => {
        const value = event.target.value;
        if (onCategoryChange) {
            onCategoryChange(value);
        } else {
            setLocalCategory(value);
        }
    };

    return (
        <section className="files-section">
            <div className="file-toolbar">
                <div className="file-toolbar-info">
                    <h3>
                        {activeCategory === 'All Files'
                            ? 'All Uploaded Files'
                            : activeCategory}
                    </h3>
                    <p>Showing {filteredFiles.length} of {files.length} files</p>
                </div>

                <div className="file-filter">
                    <label htmlFor="file-category">File format</label>
                    <select
                        id="file-category"
                        value={activeCategory}
                        onChange={handleCategoryChange}
                    >
                        {Object.keys(FILE_CATEGORIES).map((category) => (
                            <option key={category} value={category}>
                                {category}
                            </option>
                        ))}
                    </select>
                </div>
            </div>

            {filteredFiles.length > 0 ? (
                filteredFiles.map((file) => {
                    const displayNumber = fileNumberById.get(String(file.id));

                    return (
                        <div
                            key={file.id}
                            className={`selectable-file ${
                                String(selectedFile?.id) === String(file.id) ? 'selected' : ''
                            }`}
                            onClick={() => onSelectFile?.(file)}
                        >
                            <div
                                className="file-library-number"
                                title={`File ${displayNumber} in your library`}
                                style={{
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    minWidth: '30px',
                                    height: '30px',
                                    margin: '8px 10px 8px 0',
                                    padding: '0 8px',
                                    borderRadius: '8px',
                                    background: '#eef2ff',
                                    color: '#3730a3',
                                    fontWeight: 700,
                                    fontSize: '13px',
                                    verticalAlign: 'middle'
                                }}
                            >
                                {displayNumber}
                            </div>

                            <FileDetails
                                file={file}
                                displayNumber={displayNumber}
                                onUpdateSuccess={onUpdateSuccess}
                            />
                        </div>
                    );
                })
            ) : (
                <div className="empty-files-state">
                    <h3>No files found</h3>
                    <p>There are no files in this category yet.</p>
                    <button
                        type="button"
                        onClick={() => {
                            if (onCategoryChange) {
                                onCategoryChange('All Files');
                            } else {
                                setLocalCategory('All Files');
                            }
                        }}
                    >
                        View all files
                    </button>
                </div>
            )}
        </section>
    );
}

export default FileList;