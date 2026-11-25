
import { useState, useEffect } from 'react';
import FileDetails from './FileDetails';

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
    files,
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
        if (
            !Object.prototype.hasOwnProperty.call(
                FILE_CATEGORIES,
                activeCategory
            )
        ) {
            if (onCategoryChange) {
                onCategoryChange('All Files');
            } else {
                setLocalCategory('All Files');
            }
        }
    }, [activeCategory, onCategoryChange]);

    const allowedExtensions = FILE_CATEGORIES[activeCategory] || [];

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

                    <p>
                        Showing {filteredFiles.length} of {files.length} files
                    </p>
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
                filteredFiles.map((file) => (
                    <div
                        key={file.id}
                        className={`selectable-file ${
                            selectedFile?.id === file.id ? 'selected' : ''
                        }`}
                        onClick={() => onSelectFile(file)}
                    >
                        <FileDetails
                            file={file}
                            onUpdateSuccess={onUpdateSuccess}
                        />
                    </div>
                ))
            ) : (
                <div className="empty-files-state">
                    <h3>No files found</h3>
                    <p>
                        There are no files in this category yet.
                    </p>

                    <button
                        onClick={() =>
                            onCategoryChange
                                ? onCategoryChange('All Files')
                                : setLocalCategory('All Files')
                        }
                    >
                        View all files
                    </button>
                </div>
            )}

        </section>
    );
}

export default FileList;
