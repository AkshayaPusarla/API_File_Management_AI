import { useState, useEffect, useCallback } from 'react';
import './App.css';

import FileUpload from './components/FileUpload';
import FileList from './components/FileList';
import MergeFiles from './components/MergeFiles';
import Categories from './components/Categories';
import ConvertFiles from './components/ConvertFiles';
import AIWorkspace from './components/AIWorkspace';

import { getAllFiles } from './services/fileService';

function App() {
    const [files, setFiles] = useState([]);
    const [loading, setLoading] = useState(true);
    const [activePage, setActivePage] = useState('All Files');
    const [selectedFile, setSelectedFile] = useState(null);
    const [selectedCategory, setSelectedCategory] = useState('All Files');
    const [assistantExpanded, setAssistantExpanded] = useState(false);

    // Keep the API's ordering as the single source of truth for file numbers.
    // getAllFiles() should return the same id-descending order used by the backend.
    const fetchFiles = useCallback(async () => {
        try {
            const data = await getAllFiles();
            const orderedFiles = Array.isArray(data) ? data : [];
            setFiles(orderedFiles);

            setSelectedFile((currentFile) => {
                if (!currentFile) return null;
                return orderedFiles.find(
                    (file) => String(file.id) === String(currentFile.id)
                ) || null;
            });
        } catch (error) {
            console.error('Error fetching files:', error);
        } finally {
            setLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchFiles();
    }, [fetchFiles]);

    const navigationItems = [
        { name: 'All Files', icon: '▤' },
        { name: 'Categories', icon: '▣' },
        { name: 'Merge Files', icon: '⊕' },
        { name: 'Convert Files', icon: '⇄' }
    ];

    const handleFileSelection = (file) => setSelectedFile(file);

    const handleCategorySelection = (category) => {
        setSelectedCategory(category);
        setActivePage('All Files');
    };

    const handleNavigation = (page) => {
        setActivePage(page);
        if (page === 'All Files' || page === 'Categories') {
            setSelectedCategory('All Files');
        }
    };

    const toggleAssistant = () => {
        setAssistantExpanded((previous) => !previous);
    };

    const pageSubtitles = {
        'All Files': 'Manage, organize and explore your documents.',
        'Categories': 'Explore your documents by file type.',
        'Merge Files': 'Combine your PDF documents in one place.',
        'Convert Files': 'Convert documents and images into the formats you need.'
    };

    return (
        <div className={`dashboard-layout ${assistantExpanded ? 'assistant-expanded' : ''}`}>
            <aside className="sidebar">
                <div className="brand">
                    <div className="brand-icon">F</div>
                    <span>FileFlow <strong>AI</strong></span>
                </div>

                <div className="sidebar-section-label">WORKSPACE</div>

                <nav className="sidebar-navigation">
                    {navigationItems.map((item) => (
                        <button
                            key={item.name}
                            className={`nav-item ${activePage === item.name ? 'active' : ''}`}
                            onClick={() => handleNavigation(item.name)}
                            type="button"
                        >
                            <span className="nav-icon">{item.icon}</span>
                            {item.name}
                        </button>
                    ))}
                </nav>

                <div className="sidebar-footer">
                    <div className="storage-info">
                        <span>Storage</span>
                        <strong>{files.length} files</strong>
                    </div>

                    <div className="user-profile">
                        <div className="user-avatar">A</div>
                        <div>
                            <strong>My Workspace</strong>
                            <span>File Manager</span>
                        </div>
                    </div>
                </div>
            </aside>

            <main className="main-content">
                <header className="top-header">
                    <div>
                        <p className="breadcrumb">Workspace / {activePage}</p>
                        <h1>{activePage}</h1>
                        <p className="page-subtitle">{pageSubtitles[activePage]}</p>
                    </div>
                </header>

                {loading ? (
                    <div className="loading-state">Loading your files...</div>
                ) : (
                    <>
                        {activePage === 'All Files' && (
                            <>
                                <section className="upload-panel">
                                    <div className="upload-panel-heading">
                                        <div>
                                            <h2>Upload your files</h2>
                                            <p>Add documents, spreadsheets, images and more.</p>
                                        </div>
                                        <span className="upload-symbol">↑</span>
                                    </div>
                                    <FileUpload onUploadSuccess={fetchFiles} />
                                </section>

                                <section className="file-manager-section">
                                    <div className="section-heading">
                                        <div>
                                            <h2>My Files</h2>
                                            <p>Browse and manage all your uploaded files.</p>
                                        </div>
                                        <span className="file-count">{files.length} files</span>
                                    </div>

                                    <FileList
                                        files={files}
                                        onUpdateSuccess={fetchFiles}
                                        selectedFile={selectedFile}
                                        onSelectFile={handleFileSelection}
                                        selectedCategory={selectedCategory}
                                        onCategoryChange={setSelectedCategory}
                                    />
                                </section>
                            </>
                        )}

                        {activePage === 'Categories' && (
                            <Categories
                                files={files}
                                onSelectCategory={handleCategorySelection}
                            />
                        )}

                        {activePage === 'Merge Files' && (
                            <MergeFiles
                                files={files}
                                onMergeSuccess={fetchFiles}
                            />
                        )}

                        {activePage === 'Convert Files' && (
                            <ConvertFiles
                                files={files}
                                onConversionSuccess={fetchFiles}
                            />
                        )}
                    </>
                )}
            </main>

            <AIWorkspace
                selectedFile={selectedFile}
                onClearSelection={() => setSelectedFile(null)}
                onFilesChanged={fetchFiles}
                expanded={assistantExpanded}
                onToggleExpand={toggleAssistant}
                files={files}
            />
        </div>
    );
}

export default App;