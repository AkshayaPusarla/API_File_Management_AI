import { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';

import './AIWorkspace.css';

import {
    summarizeFile,
    getKeyPoints,
    askDocumentQuestion,
    analyzeImage,
    resolveFileCommand,
    confirmFileOperation,
    downloadFileToDevice
} from '../services/fileService';


function AIWorkspace({
    selectedFile,
    onClearSelection,
    onFilesChanged,
    expanded,
    onToggleExpand,
    files = []
}) {
    const [activeFile, setActiveFile] = useState(selectedFile || null);
    const [message, setMessage] = useState('');
    const [chatHistory, setChatHistory] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');
    const [pendingOperation, setPendingOperation] = useState(null);

    const [pendingSelection, setPendingSelection] = useState(null);

    const chatEndRef = useRef(null);
    const lastReferencedFilesRef = useRef([]);


    // Update active context when a file is selected.
    useEffect(() => {
        setActiveFile(selectedFile || null);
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


    // Resolve a user's duplicate-file choice using an ordinal or description.
    const resolvePendingFileSelection = (text, files = []) => {
        const normalized = text.trim().toLowerCase().replace(/[.!?]+$/, '');

        const ordinalMatch = normalized.match(
            /^(?:(?:use|select|choose)\s+)?(?:the\s+)?(1st|first|one|2nd|second|two)(?:\s+(?:one|file))?$/
        );

        if (ordinalMatch) {
            const ordinal = ordinalMatch[1];
            const index = ['1st', 'first', 'one'].includes(ordinal) ? 0 : 1;
            return files[index]
                ? { selectedFile: files[index] }
                : { message: `There is no matching file in position ${index + 1}.` };
        }

        // The UI displays this fallback when description is null or blank.
        // Treat the fallback phrase as a request for a file with no description.
        const asksForMissingDescription =
            /\bno\s+description\s+(?:available|provided|set)\b/i.test(normalized);

        if (asksForMissingDescription) {
            const matches = files.filter(
                (file) => !String(file?.description ?? '').trim()
            );

            if (matches.length === 1) return { selectedFile: matches[0] };
            if (matches.length > 1) {
                return {
                    message: 'More than one matching file has no description. Please select it by its number.'
                };
            }

            return {
                message: 'None of the matching files has an empty description.'
            };
        }

        if (/\b(description|described|having description|with description)\b/i.test(normalized)) {
            const ignored = new Set([
                'select', 'choose', 'use', 'the', 'a', 'an', 'file', 'having',
                'with', 'description', 'described', 'whose', 'that', 'which',
                'has', 'is', 'for', 'of', 'please'
            ]);
            const terms = normalized
                .replace(/\b(select|choose|use|the|file|having|with|description|described|whose|that|which|has|is|for|of|please)\b/g, ' ')
                .match(/[a-z0-9]+/g) || [];
            const keywords = [...new Set(terms.filter((term) => !ignored.has(term)))];

            if (keywords.length === 0) {
                return {
                    message: 'Please mention a word or phrase from the file description so I can identify the correct file.'
                };
            }

            const matches = files.filter((file) => {
                const description = String(file?.description || '').toLowerCase();
                return keywords.every((word) => description.includes(word));
            });

            if (matches.length === 1) return { selectedFile: matches[0] };
            if (matches.length > 1) {
                return {
                    message: 'More than one file matches that description. Please provide a more specific phrase.'
                };
            }

            return {
                message: 'I could not find a file with that description. Please try a phrase that appears in one of the descriptions.'
            };
        }

        return {
            message: `Please choose one of the ${files.length} matching files. You can say "Select 1st one", "Use the second one", or identify a file by its description.`
        };
    };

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
        const resultFiles = result.matched_files || [];
        lastReferencedFilesRef.current = resultFiles;

        // Search/list results are separate from the active document context.
        // A file becomes active only after the user explicitly selects it.

        const fileList = resultFiles.map((file) => ({
            id: getFileId(file),
            filename: getDisplayFilename(file),
            number: files.findIndex((candidate) =>
                Number(getFileId(candidate)) === Number(getFileId(file))
            ) + 1,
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

    const handleFileCommand = async (userMessage, selectedFileId = null) => {
        let command = userMessage;

        // Use the explicitly supplied file ID, or fall back to the active file.
        // This ensures commands such as "convert this to PDF" carry the
        // selected file's database ID to the backend.
        const effectiveSelectedFileId =
            selectedFileId ?? (activeFile ? getFileId(activeFile) : null);

        // Recognize "this" or "that" on its own, as well as phrases such as
        // "this file", "that document", and "this image".
        const refersToActiveFile =
            /\b(this|that)(?:\s+(?:file|document|image))?\b/i
                .test(userMessage);

        if (activeFile && refersToActiveFile) {
            command = `${userMessage}. The selected file is "${getDisplayFilename(activeFile)}".`;
        }

        // Resolve follow-up references such as "delete the second one"
        // against the most recent file results.
        const pronounFollowUp =
            /\b(both of them|both|the first one|first one|the second one|second one|the last one|last one|it|that one)\b/i
                .test(command);

        if (pronounFollowUp && lastReferencedFilesRef.current.length) {
            const previous = lastReferencedFilesRef.current;

            if (/\b(both of them|both)\b/i.test(command) && previous.length !== 2) {
                addMessage(
                    'assistant',
                    'I can resolve “both of them” only when the previous result contained exactly two files. Please specify the file numbers.'
                );
                return true;
            }

            let chosen = previous;

            if (/\b(the first one|first one)\b/i.test(command)) {
                chosen = previous.slice(0, 1);
            } else if (/\b(the second one|second one)\b/i.test(command)) {
                chosen = previous.slice(1, 2);
            } else if (/\b(the last one|last one)\b/i.test(command)) {
                chosen = previous.slice(-1);
            } else if (/\b(it|that one)\b/i.test(command)) {
                chosen = previous.slice(0, 1);
            }

            const positions = chosen
                .map((item) => {
                    const id = getFileId(item);
                    return files.findIndex(
                        (candidate) =>
                            Number(getFileId(candidate)) === Number(id)
                    ) + 1;
                })
                .filter((position) => position > 0);

            if (positions.length) {
                const action = command.match(
                    /^\s*(?:please\s+)?(delete|remove|merge|combine|convert|rename|download)\b/i
                )?.[1];

                if (action) {
                    const tail = command
                        .replace(
                            /^\s*(?:please\s+)?(?:delete|remove|merge|combine|convert|rename|download)\b/i,
                            ''
                        )
                        .trim();

                    const numbers = positions.join(' and ');
                    command = `${action} ${numbers}${
                        tail &&
                        !/^\b(?:both|both of them|the first one|first one|the second one|second one|the last one|last one|it|that one)\b/i.test(tail)
                            ? ` ${tail}`
                            : ''
                    }`;
                }
            }
        }

        const result = await resolveFileCommand(
            command,
            effectiveSelectedFileId
        );

        // Guard against an empty or malformed API response before reading fields.
        if (!result || typeof result !== 'object' || Array.isArray(result)) {
            console.error('Invalid file command response:', result);
            throw new Error('Invalid response received from the AI backend.');
        }

        console.log('File command API response:', result);

        if (Array.isArray(result.matched_files) && result.matched_files.length) {
            lastReferencedFilesRef.current = result.matched_files;
        }

        if (!result.intent) {
            throw new Error(
                result.message || 'The AI backend response is missing the intent field.'
            );
        }

        // Multi-format merge preview.
        if (result.intent === 'merge') {
            if (
                result.requires_confirmation &&
                result.confirmation_token &&
                Array.isArray(result.merge_file_ids) &&
                result.merge_file_ids.length >= 2
            ) {
                setPendingOperation(result);

                addMessage(
                    'assistant',
                    result.message || 'Please review the selected files before merging.',
                    { type: 'merge-preview' }
                );

                return true;
            }

            addMessage(
                'assistant',
                result.message || 'Unable to prepare the file merge.'
            );
            return true;
        }

        // File conversion preview. Do not confirm the operation here;
        // confirmation happens only after the user clicks the confirmation button.
        if (result.intent === 'convert') {
            if (
                result.requires_confirmation &&
                result.confirmation_token &&
                result.convert_file_id &&
                result.target_format
            ) {
                setPendingOperation(result);

                addMessage(
                    'assistant',
                    result.message || 'Please review the conversion before proceeding.',
                    { type: 'conversion-preview' }
                );

                return true;
            }

            addMessage(
                'assistant',
                result.message || 'Unable to prepare the conversion.'
            );
            return true;
        }

        // Rename, delete, and description-update confirmation.
        if (result.requires_confirmation && result.confirmation_token) {
            setPendingOperation(result);

            addMessage(
                'assistant',
                result.message || 'Please review this operation before confirming.',
                { type: 'confirmation' }
            );

            return true;
        }

        // Download an identified file.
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

            await downloadFileToDevice(result.file_id, downloadName);

            addMessage(
                'assistant',
                `Your download has started: **${downloadName}**`
            );
            return true;
        }

        // Search/list results and ambiguous destructive-operation matches.
        if (result.matched_files?.length > 0) {
            if (
                result.requires_selection &&
                result.matched_files.length > 1 &&
                ['delete', 'rename', 'update_description'].includes(result.intent)
            ) {
                setPendingSelection({
                    command: userMessage,
                    intent: result.intent,
                    files: result.matched_files
                });

                handleSearchResults(result);
                return 'selection';
            }

            handleSearchResults(result);
            return true;
        }

        if (result.intent !== 'unsupported') {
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

    const handleSelectMatchedFile = async (file) => {
        // When a destructive command is awaiting selection, clicking a
        // result must resume that command instead of only setting activeFile.
        if (pendingSelection) {
            const selectedFileId = getFileId(file);

            if (!selectedFileId) {
                addMessage('assistant', 'Unable to identify the selected file.');
                return;
            }

            setLoading(true);
            setError('');

            try {
                const originalCommand = pendingSelection.command;
                const handled = await handleFileCommand(
                    originalCommand,
                    selectedFileId
                );

                if (handled === 'selection') {
                    // Keep the refreshed candidate list if the backend still
                    // requires the user to disambiguate the files.
                    return;
                }

                if (handled) {
                    setPendingSelection(null);
                    setActiveFile(file);
                    return;
                }

                throw new Error('Unable to resume the original file operation.');
            } catch (err) {
                setError(err.message || 'Unable to select this file.');
                addMessage('assistant', `Unable to select this file: ${err.message}`);
            } finally {
                setLoading(false);
            }

            return;
        }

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
        // Capture the operation once so the same object is used throughout
        // this async handler, even if React state changes during the request.
        const operation = pendingOperation;

        if (loading) return;

        if (
            !operation ||
            typeof operation !== 'object' ||
            !operation.intent ||
            !operation.confirmation_token
        ) {
            setError('There is no valid pending operation to confirm. Please submit the command again.');
            setPendingOperation(null);
            return;
        }

        setLoading(true);
        setError('');

        try {
            const result = await confirmFileOperation(
                operation.confirmation_token
            );

            if (!result || typeof result !== 'object') {
                throw new Error('The confirmation endpoint returned an invalid response.');
            }

            if (result.success === false) {
                throw new Error(result.message || 'The operation could not be completed.');
            }

            // Multi-format merge completion.
            if (operation.intent === 'merge') {
                if (!result.merged_file?.id) {
                    throw new Error(result.message || 'File merge failed.');
                }

                const mergedFilename =
                    result.merged_file.original_filename || 'merged_document';

                setPendingOperation(null);

                addMessage(
                    'assistant',
                    `Merge completed successfully! **${mergedFilename}** has been saved to your file library.`
                );

                if (onFilesChanged) {
                    await onFilesChanged();
                }
                return;
            }

            // File conversion completion.
            if (operation.intent === 'convert') {
                if (!Array.isArray(result.converted_files) || !result.converted_files.length) {
                    throw new Error(
                        result.message || 'Conversion did not produce any files.'
                    );
                }

                const convertedFiles = result.converted_files;
                setPendingOperation(null);

                addMessage(
                    'assistant',
                    `Conversion completed successfully! **${convertedFiles.length}** converted file(s) have been saved to your library.`,
                    {
                        type: 'conversion-downloads',
                        files: convertedFiles
                    }
                );

                if (onFilesChanged) {
                    await onFilesChanged();
                }
                return;
            }

            // Rename, delete, and description-update completion.
            setPendingOperation(null);

            const deletedIds =
                result.operation === 'delete_multi'
                    ? (result.deleted_file_ids || []).map(Number)
                    : result.operation === 'delete'
                        ? [Number(result.file_id)]
                        : [];

            if (
                activeFile &&
                deletedIds.includes(Number(getFileId(activeFile)))
            ) {
                setActiveFile(null);
                lastReferencedFilesRef.current = [];

                if (onClearSelection) {
                    onClearSelection();
                }
            }

            addMessage(
                'assistant',
                result.message || 'Operation completed successfully.'
            );

            if (onFilesChanged) {
                await onFilesChanged();
            }
        } catch (err) {
            console.error('File operation confirmation failed:', err);
            setError(err.message || 'Unable to complete the operation.');

            addMessage(
                'assistant',
                `Unable to complete the operation: ${err.message || 'Unknown error'}`
            );
        } finally {
            setLoading(false);
        }
    };

    // =====================================================
    // DOWNLOAD CONVERTED FILES
    // =====================================================

    const handleDownloadConvertedFile = async (file) => {
        const fileId = getFileId(file);
        const filename = getDisplayFilename(file);

        if (!fileId) {
            addMessage(
                'assistant',
                `Unable to download **${filename}** because its file ID is missing.`
            );
            return;
        }

        try {
            await downloadFileToDevice(fileId, filename);

            addMessage(
                'assistant',
                `Download started: **${filename}**`
            );
        } catch (err) {
            addMessage(
                'assistant',
                `Unable to download **${filename}**: ${err.message || 'Unknown error'}`
            );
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


        const isAcknowledgement =
            /^(ok|okay|thanks|thank you|got it|understood)[.! ]*$/i
                .test(userMessage);

        if (isAcknowledgement) {
            addMessage(
                'assistant',
                'Great! Let me know if you need help with any of your files.'
            );
            return;
        }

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
            // Handle cancellation of a converted-file download locally.
            const isDownloadCancellation =
                /^(no|no thanks|don't download|do not download|cancel download|skip download)[.! ]*$/i
                    .test(userMessage);

            const lastAssistantMessage = [...chatHistory]
                .reverse()
                .find((chat) => chat.role === 'assistant');

            if (
                isDownloadCancellation &&
                lastAssistantMessage?.type === 'conversion-downloads'
            ) {
                addMessage(
                    'assistant',
                    'No problem! Your converted file is safely saved in File Library. You can download it whenever you need it.'
                );
                return;
              }
            // If a destructive command is waiting for duplicate-file
            // selection, resolve the choice locally and resume the original command.
            if (pendingSelection) {
                const selection = resolvePendingFileSelection(
                    userMessage,
                    pendingSelection.files
                );

                if (!selection.selectedFile) {
                    addMessage(
                        'assistant',
                        selection.message || 'Please select one of the matching files.'
                    );
                    return;
                }

                const selectedFileId = getFileId(selection.selectedFile);

                if (!selectedFileId) {
                    throw new Error('The selected file does not have a valid file ID.');
                }

                const originalCommand = pendingSelection.command;
                const commandResult = await handleFileCommand(
                    originalCommand,
                    selectedFileId
                );

                // If the backend still reports multiple matches, retain the
                // refreshed selection state instead of clearing it.
                if (commandResult === 'selection') return;

                if (commandResult) {
                    setPendingSelection(null);
                    return;
                }

                throw new Error('Unable to resume the original file operation.');
            }

            const lower = userMessage.toLowerCase();

            // Keep actual file-management operations separate from questions
            // about the currently selected document/archive.
            const isExplicitManagementCommand =
    /\b(delete|remove|rename|change the name|update the description|set the description|merge|combine|convert|download|summarize|summary|extract key points|key points)\b/i
        .test(userMessage);

            const isLibrarySearchCommand =
                /\b(find|search|show|list|locate)\b/i.test(userMessage) &&
                /\b(my|uploaded|all)\s+(files?|images?|documents?|pdfs?)\b/i.test(userMessage) &&
                !/\b(inside|within|in)\s+(this\s+)?(zip|archive|file|document)\b/i.test(userMessage);

            // If a file is active, normal questions belong to that file.
            // Do not send archive metadata questions to the general command
            // interpreter (which can return the total library file count).
            if (
                activeFile &&
                !isExplicitManagementCommand &&
                !isLibrarySearchCommand
            ) {
                await handleFileQuestion(
                    activeFile,
                    userMessage,
                    conversationHistory
                );
                return;
            }

            // Only actual file operations and library searches reach the
            // natural-language file-command resolver.
            const commandHandled = await handleFileCommand(userMessage);
            if (commandHandled) return;

            if (activeFile) {
                await handleFileQuestion(
                    activeFile,
                    userMessage,
                    conversationHistory
                );
                return;
            }

            addMessage(
                'assistant',
                'I can search your uploaded files or answer questions about a selected file. Try **Find my uploaded files** or select a file and ask me a question.'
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

                        {/* CONVERTED FILE DOWNLOADS */}
                        {chat.type === 'conversion-downloads' && (
                            <div className="converted-download-list">
                                {chat.files?.map((file, index) => (
                                    <div
                                        className="ai-confirmation-card converted-download-card"
                                        key={getFileId(file) || `${getDisplayFilename(file)}-${index}`}
                                    >
                                        <div className="conversion-detail">
                                            <span>Converted file</span>
                                            <strong>{getDisplayFilename(file)}</strong>
                                        </div>

                                        <button
                                            type="button"
                                            className="converted-download-button"
                                            onClick={() => handleDownloadConvertedFile(file)}
                                        >
                                            ↓ Download
                                        </button>
                                    </div>
                                ))}
                            </div>
                        )}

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
                                        <span className="chat-file-result-details">
                                            <strong>{item.number > 0 ? `#${item.number} ` : ''}📄 {item.filename}</strong>
                                            <small>
                                                {item.file?.description?.trim()
                                                    ? item.file.description
                                                    : 'No description available'}
                                            </small>
                                        </span>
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
                                        <strong>{(pendingOperation.file_type || getDisplayFilename(pendingOperation.matched_files?.[0] || {}).split('.').pop() || 'files').toUpperCase()} files selected for merging:</strong>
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

                                    {Array.isArray(pendingOperation.matched_files) &&
                                        pendingOperation.matched_files.length > 0 && (
                                            <div>
                                                <p>
                                                    <strong>
                                                        {pendingOperation.matched_files.length === 1
                                                            ? 'File selected:'
                                                            : 'Files selected:'}
                                                    </strong>
                                                </p>
                                                <ol>
                                                    {pendingOperation.matched_files.map((file, index) => (
                                                        <li key={getFileId(file) || `${getDisplayFilename(file)}-${index}`}>
                                                            {getDisplayFilename(file)}
                                                        </li>
                                                    ))}
                                                </ol>
                                            </div>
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