import { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';

import {
    summarizeFile,
    getKeyPoints,
    askDocumentQuestion,
    analyzeImage,
    resolveFileCommand,
    confirmFileOperation,
    downloadFileToDevice,
    mergeFiles,
    convertFile
} from '../services/fileService';


function AIWorkspace({
    selectedFile,
    onClearSelection,
    onFilesChanged,
    expanded,
    onToggleExpand
}) {
    const [activeFile, setActiveFile] = useState(selectedFile || null);
    const [message, setMessage] = useState('');
    const [chatHistory, setChatHistory] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const [pendingOperation, setPendingOperation] = useState(null);

    const chatEndRef = useRef(null);

    // Update active context when a file is selected.
    useEffect(() => {
        if (selectedFile) {
            setActiveFile(selectedFile);
        }
    }, [selectedFile]);

    // Scroll to the latest chat message.
    useEffect(() => {
        chatEndRef.current?.scrollIntoView({
            behavior: 'smooth',
            block: 'end'
        });
    }, [chatHistory, loading]);

    const getDisplayFilename = (file) =>
        file?.original_filename ||
        file?.filename ||
        file?.name ||
        file?.file_name ||
        'Unknown filename';

    const getExtension = (file) => {
        const name = getDisplayFilename(file);

        return name.includes('.')
            ? name.split('.').pop().toLowerCase()
            : '';
    };

    const imageExtensions = ['jpg', 'jpeg', 'png', 'webp'];

    const documentExtensions = [
        'pdf', 'doc', 'docx', 'rtf',
        'xlsx', 'xls', 'xlsm', 'csv',
        'txt', 'md', 'rst', 'zip'
    ];

    const activeExtension = getExtension(activeFile);
    const isImage = imageExtensions.includes(activeExtension);
    const isDocument = documentExtensions.includes(activeExtension);

    const formatAIResponse = (content) => {
        if (typeof content !== 'string') return '';

        return content
            .replace(/<br\s*\/?>/gi, '\n')
            .replace(/\\\*/g, '*');
    };

    const addMessage = (role, content, extra = {}) => {
        setChatHistory((previous) => [
            ...previous,
            {
                id: `${Date.now()}-${Math.random()}`,
                role,
                content,
                ...extra
            }
        ]);
    };

    const getFileId = (file) => file?.id || file?.file_id;

    // =====================================================
    // IMAGE ACTIONS
    // =====================================================

    const handleImageAction = async (file, action) => {
        const prompts = {
            summary:
                'Provide a concise summary of this image. Describe the main subjects, scene, important visual details, and overall context.',
            keypoints:
                'Extract the most important key points from this image. Present them as a numbered list with clear, concise points.'
        };

        const result = await analyzeImage(
            getFileId(file),
            prompts[action]
        );

        return result?.answer || 'No response was returned for this image.';
    };

    // =====================================================
    // SUMMARIZE FILE
    // =====================================================

    const handleSummarize = async (file = activeFile) => {
        if (!file || loading) return;

        const fileName = getDisplayFilename(file);
        const imageFile = imageExtensions.includes(getExtension(file));

        addMessage('user', 'Summarize this file', {
            filename: fileName
        });

        setLoading(true);
        setError('');

        try {
            let answer;

            if (imageFile) {
                answer = await handleImageAction(file, 'summary');
            } else {
                const result = await summarizeFile(getFileId(file));
                answer = result?.summary || 'No summary was returned.';
            }

            addMessage('assistant', answer, {
                filename: fileName
            });
        } catch (err) {
            setError(err.message || 'Unable to summarize this file.');

            addMessage(
                'assistant',
                `Unable to summarize the file: ${err.message}`
            );
        } finally {
            setLoading(false);
        }
    };

    // =====================================================
    // EXTRACT KEY POINTS
    // =====================================================

    const handleKeyPoints = async (file = activeFile) => {
        if (!file || loading) return;

        const fileName = getDisplayFilename(file);
        const imageFile = imageExtensions.includes(getExtension(file));

        addMessage('user', 'Give me the key points about this file', {
            filename: fileName
        });

        setLoading(true);
        setError('');

        try {
            let answer;

            if (imageFile) {
                answer = await handleImageAction(file, 'keypoints');
            } else {
                const result = await getKeyPoints(getFileId(file));
                answer = result?.key_points || 'No key points were returned.';
            }

            addMessage('assistant', answer, {
                filename: fileName
            });
        } catch (err) {
            setError(err.message || 'Unable to extract key points.');

            addMessage(
                'assistant',
                `Unable to extract key points: ${err.message}`
            );
        } finally {
            setLoading(false);
        }
    };

    // =====================================================
    // DOCUMENT AND IMAGE QUESTIONS
    // =====================================================

    const handleFileQuestion = async (
        file,
        question,
        conversationHistory = []
    ) => {
        if (!file) {
            addMessage(
                'assistant',
                'Please select a file or search for a file first.'
            );
            return;
        }

        const fileName = getDisplayFilename(file);
        const extension = getExtension(file);
        const imageFile = imageExtensions.includes(extension);
        const documentFile = documentExtensions.includes(extension);

        if (!imageFile && !documentFile) {
            addMessage(
                'assistant',
                'AI analysis is not currently supported for this file format.'
            );
            return;
        }

        setActiveFile(file);
        setLoading(true);
        setError('');

        try {
            const result = imageFile
                ? await analyzeImage(getFileId(file), question)
                : await askDocumentQuestion(
                    getFileId(file),
                    question,
                    conversationHistory
                );

            const answer = result?.answer || 'The AI returned an empty response.';

            addMessage('assistant', answer, {
                filename: fileName
            });
        } catch (err) {
            setError(err.message || 'Unable to analyze this file.');

            addMessage(
                'assistant',
                `Unable to analyze the file: ${err.message}`
            );
        } finally {
            setLoading(false);
        }
    };

    // =====================================================
    // SEARCH RESULTS
    // =====================================================

    const handleSearchResults = (result) => {
        const files = result.matched_files || [];

        // Search/list results are separate from the active document context.
        // A file becomes active only after the user explicitly selects it.

        const fileList = files.map((file) => ({
            id: getFileId(file),
            filename: getDisplayFilename(file),
            file
        }));

        addMessage(
            'assistant',
            result.message || 'Here are the matching files:',
            {
                type: 'file-results',
                files: fileList
            }
        );
    };

    // =====================================================
    // AI FILE COMMANDS
    // =====================================================

    const handleFileCommand = async (userMessage) => {

        // Support commands such as:
        // "Convert this file to PDF"
        // when a file is already selected.
        let command = userMessage;

        const refersToActiveFile =
            /\b(this file|this document|this image|that file|that document|that image)\b/i
                .test(userMessage);

        if (activeFile && refersToActiveFile) {
            command = `${userMessage}. The selected file is "${getDisplayFilename(activeFile)}".`;
        }

        const result = await resolveFileCommand(command);

        console.log('File command API response:', result);

        // =================================================
        // PDF MERGE PREVIEW
        // =================================================

        if (result.intent === 'merge') {
            if (
                result.requires_confirmation &&
                Array.isArray(result.merge_file_ids) &&
                result.merge_file_ids.length >= 2
            ) {
                setPendingOperation(result);

                addMessage(
                    'assistant',
                    result.message ||
                        'Please review the selected PDF files before merging.',
                    {
                        type: 'merge-preview'
                    }
                );

                return true;
            }

            addMessage(
                'assistant',
                result.message || 'Unable to prepare the PDF merge.'
            );

            return true;
        }

        // =================================================
        // FILE CONVERSION PREVIEW
        // =================================================

        if (result.intent === 'convert') {

            if (
                result.requires_confirmation &&
                result.convert_file_id &&
                result.target_format
            ) {
                setPendingOperation(result);

                addMessage(
                    'assistant',
                    result.message ||
                        'Please review the conversion before proceeding.',
                    {
                        type: 'conversion-preview'
                    }
                );

                return true;
            }

            addMessage(
                'assistant',
                result.message || 'Unable to prepare the conversion.'
            );

            return true;
        }

        // =================================================
        // EXISTING RENAME / DELETE / DESCRIPTION CONFIRMATION
        // =================================================

        if (
            result.requires_confirmation &&
            result.confirmation_token
        ) {
            setPendingOperation(result);

            addMessage(
                'assistant',
                result.message || 'Please review this operation before confirming.',
                {
                    type: 'confirmation'
                }
            );

            return true;
        }

        // =================================================
        // EXISTING DOWNLOAD OPERATION
        // =================================================

        if (
            result.intent === 'download' &&
            result.file_id &&
            !result.requires_selection
        ) {
            const file = result.matched_files?.[0];

            const downloadName =
                getDisplayFilename(file) !== 'Unknown filename'
                    ? getDisplayFilename(file)
                    : result.filename || 'download';

            await downloadFileToDevice(
                result.file_id,
                downloadName
            );

            addMessage(
                'assistant',
                `Your download has started: **${downloadName}**`
            );

            return true;
        }

        // =================================================
        // SEARCH / LIST RESULTS
        // =================================================

        if (result.matched_files?.length > 0) {
            handleSearchResults(result);

            if (result.requires_selection && result.matched_files.length > 1) {
                addMessage(
                    'assistant',
                    'More than one file matches. Please select the exact file you want to use.'
                );
            }

            return true;
        }

        if (result.intent && result.intent !== 'unsupported') {
            addMessage(
                'assistant',
                result.message || 'Your request has been processed.'
            );

            return true;
        }

        return false;
    };
        // =====================================================
    // SELECT A MATCHED FILE
    // =====================================================

    const handleSelectMatchedFile = (file) => {
        setActiveFile(file);

        addMessage(
            'assistant',
            `**${getDisplayFilename(file)}** is now the active file. You can ask me questions about it.`
        );
    };

    // =====================================================
    // CONFIRM OPERATIONS
    // =====================================================

    const handleConfirmOperation = async () => {
        if (!pendingOperation || loading) return;

        setLoading(true);
        setError('');

        try {

            // =================================================
            // PDF MERGE
            // =================================================

            if (pendingOperation.intent === 'merge') {
                const fileIds = pendingOperation.merge_file_ids;

                if (!fileIds || fileIds.length < 2) {
                    throw new Error(
                        'At least two PDF files are required.'
                    );
                }

                const result = await mergeFiles(fileIds);

                const mergedFilename =
                    result.original_filename ||
                    result.filename ||
                    'merged_document.pdf';

                setPendingOperation(null);

                addMessage(
                    'assistant',
                    `PDF merge completed successfully! **${mergedFilename}** has been saved to your file library.`
                );

                if (onFilesChanged) {
                    await onFilesChanged();
                }

                return;
            }

            // =================================================
            // FILE CONVERSION
            // =================================================

            if (pendingOperation.intent === 'convert') {

                const fileId = pendingOperation.convert_file_id;
                const targetFormat = pendingOperation.target_format;

                if (!fileId || !targetFormat) {
                    throw new Error(
                        'Conversion information is missing.'
                    );
                }

                const result = await convertFile(
                    fileId,
                    targetFormat
                );

                if (!result?.success || !result.converted_files?.length) {
                    throw new Error(
                        result?.message || 'Conversion did not produce any files.'
                    );
                }

                const convertedFiles = result.converted_files;

                setPendingOperation(null);

                addMessage(
                    'assistant',
                    `Conversion completed successfully! **${convertedFiles.length}** converted file(s) have been saved to your library.`
                );

                // Refresh library before starting downloads.
                if (onFilesChanged) {
                    await onFilesChanged();
                }

                // Download every generated output.
                // PDF-to-image conversions can generate multiple files.
                let downloadErrors = [];

                for (const file of convertedFiles) {
                    try {
                        await downloadFileToDevice(
                            file.id,
                            file.original_filename
                        );
                    } catch (downloadError) {
                        console.error(
                            'Converted file download error:',
                            downloadError
                        );

                        downloadErrors.push(file.original_filename);
                    }
                }

                if (downloadErrors.length > 0) {
                    addMessage(
                        'assistant',
                        `The converted files are saved in your library, but automatic downloading failed for: ${downloadErrors.join(', ')}. You can download them from the file list.`
                    );
                } else {
                    addMessage(
                        'assistant',
                        'Your converted file download(s) have started.'
                    );
                }

                return;
            }

            // =================================================
            // EXISTING RENAME / DELETE / DESCRIPTION UPDATE
            // =================================================

            if (!pendingOperation.confirmation_token) {
                throw new Error('Confirmation token is missing.');
            }

            const result = await confirmFileOperation(
                pendingOperation.confirmation_token
            );

            setPendingOperation(null);

            addMessage(
                'assistant',
                result.message || 'Operation completed successfully.'
            );

            if (onFilesChanged) {
                await onFilesChanged();
            }

        } catch (err) {
            setError(err.message || 'Unable to complete the operation.');

            addMessage(
                'assistant',
                `Unable to complete the operation: ${err.message}`
            );
        } finally {
            setLoading(false);
        }
    };

    // =====================================================
    // CANCEL OPERATION
    // =====================================================

    const handleCancelOperation = () => {
        setPendingOperation(null);

        addMessage(
            'assistant',
            'The operation was cancelled.'
        );
    };

    // =====================================================
    // SEND CHAT MESSAGE
    // =====================================================

    const handleSendMessage = async (customMessage = null) => {
        const userMessage = (customMessage ?? message).trim();

        if (!userMessage || loading || pendingOperation) return;

        setMessage('');
        setError('');

        addMessage('user', userMessage, {
            filename: activeFile
                ? getDisplayFilename(activeFile)
                : null
        });

        // Prepare recent conversation history.
        const conversationHistory = chatHistory
            .filter((chat) =>
                (chat.role === 'user' || chat.role === 'assistant') &&
                typeof chat.content === 'string' &&
                chat.content.trim()
            )
            .slice(-8)
            .map((chat) => ({
                role: chat.role,
                content: chat.content.slice(0, 4000)
            }));

        setLoading(true);

        try {
            // First interpret file-management commands.
            const commandHandled = await handleFileCommand(userMessage);

            if (commandHandled) return;

            const lower = userMessage.toLowerCase();

            const refersToCurrentFile =
                /\b(this file|that file|the file|this image|that image|this document|that document|it|its|their)\b/i
                    .test(userMessage);

            const hasActiveFile = !!activeFile;

            if (
                hasActiveFile &&
                /\b(summarize|summarise|summary)\b/.test(lower)
            ) {
                await runInlineAction(activeFile, 'summary');
                return;
            }

            if (
                hasActiveFile &&
                /\b(key points|keypoint|important points)\b/.test(lower)
            ) {
                await runInlineAction(activeFile, 'keypoints');
                return;
            }

            const asksAboutImage =
                /\b(image|photo|picture|visual|shown in)\b/i.test(userMessage);

            if (hasActiveFile && asksAboutImage && !isImage) {
                addMessage(
                    'assistant',
                    'Your currently selected file is not an image. Please search for and select the image you want me to analyze.'
                );
                return;
            }

            const isClearlyDocumentQuestion =
                /\b(explain|describe|summarize|summarise|summary|key points|what does|what is|who is|when was|where is|according to|in the document|in this document)\b/i
                    .test(userMessage);

            if (
                hasActiveFile &&
                (refersToCurrentFile || isClearlyDocumentQuestion)
            ) {
                await handleFileQuestion(
                    activeFile,
                    userMessage,
                    conversationHistory
                );

                return;
            }

            addMessage(
                'assistant',
                'I can search your uploaded files or answer questions about a selected file. Try something like **Find my image files** or select a file and ask me a question.'
            );

        } catch (err) {
            console.error('Assistant error:', err);

            setError(err.message || 'Unable to process your request.');

            addMessage(
                'assistant',
                `Sorry, something went wrong: ${err.message}`
            );
        } finally {
            setLoading(false);
        }
    };

    // =====================================================
    // QUICK ACTIONS
    // =====================================================

    const runInlineAction = async (file, action) => {
        const fileName = getDisplayFilename(file);
        const imageFile = imageExtensions.includes(getExtension(file));

        try {
            let answer;

            if (imageFile) {
                answer = await handleImageAction(file, action);
            } else if (action === 'summary') {
                const result = await summarizeFile(getFileId(file));
                answer = result?.summary || 'No summary was returned.';
            } else {
                const result = await getKeyPoints(getFileId(file));
                answer = result?.key_points || 'No key points were returned.';
            }

            addMessage('assistant', answer, {
                filename: fileName
            });

        } catch (err) {
            addMessage(
                'assistant',
                `Unable to complete the request: ${err.message}`
            );
        }
    };

    // =====================================================
    // SEARCH DETECTION
    // =====================================================

    const resultIsFileSearch = (messageText) => {
        return /\b(find|search|list|show|get|locate)\b/.test(messageText) &&
            /\b(files?|images?|documents?|pdfs?|excel|spreadsheets?|photos?)\b/.test(messageText);
    };

    // =====================================================
    // INPUT HANDLING
    // =====================================================

    const handleKeyDown = (event) => {
        if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            handleSendMessage();
        }
    };

    const handleClearSelection = () => {
        setActiveFile(null);

        if (onClearSelection) {
            onClearSelection();
        }

        setError('');
    };

    // =====================================================
    // UI
    // =====================================================

    return (
        <aside className={`ai-workspace ${expanded ? 'expanded' : ''}`}>

            <div className="ai-workspace-header">
                <div className="ai-heading-icon">✦</div>

                <div className="ai-heading-text">
                    <h2>AI Assistant</h2>
                    <p>Your intelligent workspace</p>
                </div>

                <button
                    type="button"
                    className="ai-expand-button"
                    onClick={onToggleExpand}
                    title={expanded ? 'Collapse assistant' : 'Expand assistant'}
                >
                    {expanded ? '⤡' : '⤢'}
                </button>
            </div>
                        {activeFile && (
                <div className="selected-file-info">
                    <div className="selected-file-heading">
                        <span>ACTIVE FILE CONTEXT</span>

                        <button
                            type="button"
                            className="clear-selection-button"
                            onClick={handleClearSelection}
                        >
                            ✕ Clear
                        </button>
                    </div>

                    <h3>📄 {getDisplayFilename(activeFile)}</h3>

                    <p>
                        {isImage
                            ? 'Image analysis with Qwen Vision'
                            : isDocument
                                ? 'Document analysis with GPT-OSS 20B'
                                : 'File context available'}
                    </p>
                </div>
            )}

            {activeFile && (isImage || isDocument) && (
                <div className="ai-actions">
                    <h4>Quick Actions</h4>

                    <div className="ai-quick-actions">
                        <button
                            type="button"
                            onClick={() => handleSummarize(activeFile)}
                            disabled={loading || !!pendingOperation}
                        >
                            ✦ {isImage ? 'Summarize Image' : 'Summarize'}
                        </button>

                        <button
                            type="button"
                            onClick={() => handleKeyPoints(activeFile)}
                            disabled={loading || !!pendingOperation}
                        >
                            ☷ Key Points
                        </button>
                    </div>
                </div>
            )}

            <div className="ai-chat-history">

                {chatHistory.length === 0 && (
                    <div className="ai-empty-state">
                        <div className="ai-empty-icon">✧</div>

                        <h3>How can I help you?</h3>

                        <p>
                            Search your files, ask questions about documents
                            and images, summarize content or manage files
                            using natural language.
                        </p>

                        <p className="ai-empty-hint">
                            Try: Find my image files.
                        </p>
                    </div>
                )}

                {chatHistory.map((chat) => (
                    <div
                        className={`unified-chat-message ${
                            chat.role === 'user'
                                ? 'user-message'
                                : 'assistant-message'
                        }`}
                        key={chat.id}
                    >
                        <div className="chat-message-role">
                            {chat.role === 'user' ? 'You' : 'FileFlow AI'}
                        </div>

                        {chat.filename && (
                            <div className="chat-context-label">
                                📄 {chat.filename}
                            </div>
                        )}

                        <div className="chat-message-content">
                            <ReactMarkdown>
                                {formatAIResponse(chat.content)}
                            </ReactMarkdown>
                        </div>

                        {/* FILE SEARCH RESULTS */}
                        {chat.type === 'file-results' && (
                            <div className="chat-file-results">
                                {chat.files.map((item) => (
                                    <button
                                        type="button"
                                        className="chat-file-result"
                                        key={item.id || item.filename}
                                        onClick={() =>
                                            handleSelectMatchedFile(item.file)
                                        }
                                    >
                                        📄 {item.filename}
                                        <span>Use this file</span>
                                    </button>
                                ))}
                            </div>
                        )}

                        {/* PDF MERGE PREVIEW */}
                        {chat.type === 'merge-preview' &&
                            pendingOperation?.intent === 'merge' && (
                                <div className="ai-confirmation-card merge-preview-card">

                                    <p>
                                        <strong>PDF files selected for merging:</strong>
                                    </p>

                                    <ol className="merge-file-list">
                                        {pendingOperation.matched_files?.map(
                                            (file, index) => (
                                                <li key={file.id}>
                                                    <span className="merge-file-number">
                                                        {index + 1}.
                                                    </span>

                                                    <span>
                                                        {getDisplayFilename(file)}
                                                    </span>
                                                </li>
                                            )
                                        )}
                                    </ol>

                                    <p className="merge-order-note">
                                        The files will be merged in this order.
                                    </p>

                                    <div className="ai-confirmation-actions">
                                        <button
                                            type="button"
                                            onClick={handleConfirmOperation}
                                            disabled={loading}
                                        >
                                            {loading ? 'Merging...' : 'Confirm Merge'}
                                        </button>

                                        <button
                                            type="button"
                                            onClick={handleCancelOperation}
                                            disabled={loading}
                                        >
                                            Cancel
                                        </button>
                                    </div>
                                </div>
                            )}

                        {/* FILE CONVERSION PREVIEW */}
                        {chat.type === 'conversion-preview' &&
                            pendingOperation?.intent === 'convert' && (
                                <div className="ai-confirmation-card conversion-preview-card">

                                    <h4>File Conversion Preview</h4>

                                    <div className="conversion-detail">
                                        <span>Source file</span>
                                        <strong>
                                            {pendingOperation.source_filename}
                                        </strong>
                                    </div>

                                    <div className="conversion-detail">
                                        <span>Target format</span>
                                        <strong>
                                            {pendingOperation.target_format?.toUpperCase()}
                                        </strong>
                                    </div>

                                    <div className="conversion-detail">
                                        <span>Expected output</span>
                                        <strong>
                                            {pendingOperation.preview_filename}
                                        </strong>
                                    </div>

                                    <p className="conversion-note">
                                        The converted file will be saved in your file library.
                                    </p>

                                    <div className="ai-confirmation-actions">
                                        <button
                                            type="button"
                                            onClick={handleConfirmOperation}
                                            disabled={loading}
                                        >
                                            {loading ? 'Converting...' : 'Confirm Conversion'}
                                        </button>

                                        <button
                                            type="button"
                                            onClick={handleCancelOperation}
                                            disabled={loading}
                                        >
                                            Cancel
                                        </button>
                                    </div>
                                </div>
                            )}

                        {/* RENAME / DELETE / DESCRIPTION CONFIRMATION */}
                        {chat.type === 'confirmation' &&
                            pendingOperation &&
                            pendingOperation.intent !== 'merge' &&
                            pendingOperation.intent !== 'convert' && (
                                <div className="ai-confirmation-card">

                                    {pendingOperation.filename && (
                                        <p>
                                            <strong>File:</strong>{' '}
                                            {pendingOperation.filename}
                                        </p>
                                    )}

                                    {pendingOperation.new_filename && (
                                        <p>
                                            <strong>New name:</strong>{' '}
                                            {pendingOperation.new_filename}
                                        </p>
                                    )}

                                    {pendingOperation.proposed_filename && (
                                        <p>
                                            <strong>New name:</strong>{' '}
                                            {pendingOperation.proposed_filename}
                                        </p>
                                    )}

                                    {pendingOperation.proposed_description && (
                                        <p>
                                            <strong>New description:</strong>{' '}
                                            {pendingOperation.proposed_description}
                                        </p>
                                    )}

                                    <div className="ai-confirmation-actions">
                                        <button
                                            type="button"
                                            onClick={handleConfirmOperation}
                                            disabled={loading}
                                        >
                                            Confirm
                                        </button>

                                        <button
                                            type="button"
                                            onClick={handleCancelOperation}
                                            disabled={loading}
                                        >
                                            Cancel
                                        </button>
                                    </div>
                                </div>
                            )}
                    </div>
                ))}

                {loading && (
                    <div className="assistant-typing">
                        <span></span>
                        <span></span>
                        <span></span>
                        <p>FileFlow AI is thinking...</p>
                    </div>
                )}

                {error && <p className="ai-error">{error}</p>}

                <div ref={chatEndRef} />
            </div>

            <div className="unified-chat-input">
                <textarea
                    value={message}
                    onChange={(event) => setMessage(event.target.value)}
                    onKeyDown={handleKeyDown}
                    placeholder="Ask anything or manage your files..."
                    rows={2}
                    disabled={loading || !!pendingOperation}
                />

                <button
                    type="button"
                    onClick={() => handleSendMessage()}
                    disabled={
                        !message.trim() ||
                        loading ||
                        !!pendingOperation
                    }
                >
                    ↑
                </button>
            </div>

            <p className="ai-footer-note">
                FileFlow AI can search, understand and manage your documents.
            </p>
        </aside>
    );
}

export default AIWorkspace;