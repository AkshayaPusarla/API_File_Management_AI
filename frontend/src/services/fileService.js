const API_URL = "http://127.0.0.1:8000/files";
const AI_API_URL = "http://127.0.0.1:8000/ai";

const getErrorMessage = async (response, fallback) => {
    try {
        const error = await response.json();
        return error.detail || error.message || fallback;
    } catch {
        return fallback;
    }
};

export const uploadFile = async (file, description = "") => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("description", description);

    const response = await fetch(`${API_URL}/upload`, {
        method: "POST",
        body: formData
    });

    if (!response.ok) {
        throw new Error(await getErrorMessage(response, "File upload failed"));
    }

    return response.json();
};

export const uploadFiles = async (files, description = "") => {
    const formData = new FormData();

    Array.from(files).forEach((file) => {
        formData.append("files", file);
    });

    formData.append("description", description);

    const response = await fetch(`${API_URL}/upload-multiple`, {
        method: "POST",
        body: formData
    });

    if (!response.ok) {
        throw new Error(await getErrorMessage(response, "Batch upload failed"));
    }

    return response.json();
};

export const getAllFiles = async () => {
    const response = await fetch(`${API_URL}/`);

    if (!response.ok) {
        throw new Error(await getErrorMessage(response, "Failed to fetch files"));
    }

    return response.json();
};

export const downloadFile = async (fileId) => {
    const response = await fetch(`${API_URL}/${fileId}/download`);

    if (!response.ok) {
        throw new Error(await getErrorMessage(response, "Failed to download file"));
    }

    return response.blob();
};

export const downloadFileToDevice = async (fileId, filename = "download") => {
    const blob = await downloadFile(fileId);
    const blobUrl = window.URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = blobUrl;
    link.download = filename;

    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    window.setTimeout(() => {
        window.URL.revokeObjectURL(blobUrl);
    }, 1000);

    return true;
};

export const updateFile = async (fileId, description) => {
    const response = await fetch(`${API_URL}/${fileId}`, {
        method: "PUT",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({ description })
    });

    if (!response.ok) {
        throw new Error(await getErrorMessage(response, "Failed to update file"));
    }

    return response.json();
};

export const deleteFile = async (fileId) => {
    const response = await fetch(`${API_URL}/${fileId}`, {
        method: "DELETE"
    });

    if (!response.ok) {
        throw new Error(await getErrorMessage(response, "Failed to delete file"));
    }

    return response.json();
};

// Supports PDF, DOCX and XLSX. The backend determines the merge
// implementation from the selected files' extensions.
export const mergeFiles = async (fileIds) => {
    const response = await fetch(`${API_URL}/merge`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(fileIds)
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Failed to merge selected files")
        );
    }

    return response.json();
};

// =====================================================
// AI DOCUMENT OPERATIONS
// =====================================================

export const summarizeFile = async (fileId) => {
    const response = await fetch(`${AI_API_URL}/summarize/${fileId}`, {
        method: "POST"
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Failed to summarize document")
        );
    }

    return response.json();
};

export const getKeyPoints = async (fileId) => {
    const response = await fetch(`${AI_API_URL}/key-points/${fileId}`, {
        method: "POST"
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Failed to extract key points")
        );
    }

    return response.json();
};

export const askDocumentQuestion = async (
    fileId,
    question,
    conversationHistory = []
) => {
    const response = await fetch(`${AI_API_URL}/ask/${fileId}`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            question,
            conversation_history: conversationHistory
        })
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Failed to answer question")
        );
    }

    return response.json();
};

export const analyzeImage = async (fileId, question) => {
    const response = await fetch(`${AI_API_URL}/analyze-image/${fileId}`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({ question })
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Image analysis failed")
        );
    }

    return response.json();
};

// =====================================================
// AI FILE COMMANDS
// =====================================================

export const resolveFileCommand = async (
    command,
    selectedFileId = null
) => {
    const response = await fetch(`${AI_API_URL}/file-command/resolve`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            command,
            selected_file_id: selectedFileId
        })
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Unable to process file command")
        );
    }

    return response.json();
};

export const convertFile = async (fileId, targetFormat) => {
    const response = await fetch(`${API_URL}/convert/${fileId}`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            target_format: targetFormat
        })
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Failed to convert file");
    }

    return data;
};

export const confirmFileOperation = async (confirmationToken) => {
    const response = await fetch(`${AI_API_URL}/file-command/confirm`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            confirmation_token: confirmationToken
        })
    });

    if (!response.ok) {
        throw new Error(
            await getErrorMessage(response, "Unable to confirm file operation")
        );
    }

    return response.json();
};