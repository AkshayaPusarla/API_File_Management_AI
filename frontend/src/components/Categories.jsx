
import './Categories.css';

const CATEGORIES = [
    {
        name: 'PDF Documents',
        extensions: ['.pdf'],
        icon: 'PDF',
        className: 'category-pdf',
        description: 'Portable document files'
    },
    {
        name: 'Word Documents',
        extensions: ['.doc', '.docx', '.rtf'],
        icon: 'DOC',
        className: 'category-word',
        description: 'Word processing documents'
    },
    {
        name: 'Excel & Spreadsheets',
        extensions: ['.xlsx', '.xls', '.xlsm', '.csv'],
        icon: 'XLS',
        className: 'category-excel',
        description: 'Spreadsheets and data files'
    },
    {
        name: 'Images',
        extensions: ['.jpg', '.jpeg', '.png', '.gif', '.webp'],
        icon: 'IMG',
        className: 'category-images',
        description: 'Photos and image files'
    },
    {
        name: 'Text Documents',
        extensions: ['.txt', '.text', '.md', '.rst'],
        icon: 'TXT',
        className: 'category-text',
        description: 'Plain text and Markdown files'
    },
    {
        name: 'Archives',
        extensions: ['.zip'],
        icon: 'ZIP',
        className: 'category-archives',
        description: 'Compressed archive files'
    }
];

function getExtension(file) {
    const filename = file.original_filename || file.filename || '';
    const lastDot = filename.lastIndexOf('.');

    return lastDot >= 0
        ? filename.substring(lastDot).toLowerCase()
        : '';
}

function Categories({ files, onSelectCategory }) {
    return (
        <section className="categories-page">

            <div className="categories-intro">
                <div>
                    <h2>Explore your categories</h2>
                    <p>
                        Your documents are automatically organized
                        by file format.
                    </p>
                </div>

                <div className="categories-total">
                    <span>Total Files</span>
                    <strong>{files.length}</strong>
                </div>
            </div>

            <div className="category-grid">

                {CATEGORIES.map((category) => {
                    const count = files.filter((file) =>
                        category.extensions.includes(getExtension(file))
                    ).length;

                    return (
                        <button
                            type="button"
                            key={category.name}
                            className="category-card"
                            onClick={() => onSelectCategory(category.name)}
                        >
                            <div className="category-card-top">
                                <div className={`category-icon ${category.className}`}>
                                    {category.icon}
                                </div>

                                <span className="category-arrow">↗</span>
                            </div>

                            <div className="category-card-content">
                                <h3>{category.name}</h3>
                                <p>{category.description}</p>
                            </div>

                            <div className="category-card-footer">
                                <strong>{count}</strong>
                                <span>
                                    {count === 1 ? 'file' : 'files'}
                                </span>
                                <span className="category-view">
                                    View files →
                                </span>
                            </div>
                        </button>
                    );
                })}

            </div>

            <div className="categories-note">
                <span>✦</span>
                <p>
                    Categories are updated automatically whenever
                    you upload or delete a file.
                </p>
            </div>

        </section>
    );
}

export default Categories;
