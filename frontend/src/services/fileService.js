
const API_URL = "http://127.0.0.1:8000/files";
const AI_API_URL = "http://127.0.0.1:8000/ai";


// =====================================================
// FILE UPLOAD AND RETRIEVAL
// =====================================================

export const uploadFile = async (file, description = "") => {
    const formData = new FormData();

    formData.append("file", file);
    formData.append("description", description);

    const response = await fetch(`${API_URL}/upload`, {
        method: "POST",
        body: formData
    });

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "File upload failed");
    }

    return await response.json();
};


export const getAllFiles = async () => {
    const response = await fetch(`${API_URL}/`);

    if (!response.ok) {
        throw new Error("Failed to fetch files");
    }

    return await response.json();
};


// =====================================================
// FILE DOWNLOAD
// =====================================================

// Returns the downloaded file as a Blob.
export const downloadFile = async (fileId) => {
    const response = await fetch(
        `${API_URL}/${fileId}/download`
    );

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to download file");
    }

    return await response.blob();
};


// Downloads a file directly to the user's device.
export const downloadFileToDevice = async (
    fileId,
    filename = "download"
) => {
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


// =====================================================
// UPDATE AND DELETE FILES
// =====================================================

export const updateFile = async (fileId, description) => {
    const response = await fetch(`${API_URL}/${fileId}`, {
        method: "PUT",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            description
        })
    });

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to update file");
    }

    return await response.json();
};


export const deleteFile = async (fileId) => {
    const response = await fetch(`${API_URL}/${fileId}`, {
        method: "DELETE"
    });

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to delete file");
    }

    return await response.json();
};




// Convert an existing file to another supported format.


// Convert an existing file to a supported target format.
export const convertFile = async (fileId, targetFormat) => {
    const response = await fetch(`${API_URL}/${fileId}/convert`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target_format: targetFormat })
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            data.detail || data.message || "File conversion failed"
        );
    }

    return data;
};




// =====================================================
// PDF MERGE
// =====================================================

export const mergeFiles = async (fileIds) => {
    if (!Array.isArray(fileIds) || fileIds.length < 2) {
        throw new Error("Select at least two PDF files to merge.");
    }

    const response = await fetch(`${API_URL}/merge`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(fileIds)
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Failed to merge PDF files");
    }

    return data;
};


// =====================================================
// AI DOCUMENT OPERATIONS
// =====================================================

export const summarizeFile = async (fileId) => {
    const response = await fetch(
        `${AI_API_URL}/summarize/${fileId}`,
        {
            method: "POST"
        }
    );

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to summarize document");
    }

    return await response.json();
};


export const getKeyPoints = async (fileId) => {
    const response = await fetch(
        `${AI_API_URL}/key-points/${fileId}`,
        {
            method: "POST"
        }
    );

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to extract key points");
    }

    return await response.json();
};


// Document Q&A with conversation history.
export const askDocumentQuestion = async (
    fileId,
    question,
    conversationHistory = []
) => {
    const response = await fetch(
        `${AI_API_URL}/ask/${fileId}`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                question,
                conversation_history: conversationHistory
            })
        }
    );

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Failed to answer question");
    }

    return await response.json();
};


// Analyze an uploaded image.
export const analyzeImage = async (fileId, question) => {
    const response = await fetch(
        `${AI_API_URL}/analyze-image/${fileId}`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ question })
        }
    );

    if (!response.ok) {
        const error = await response.json();
        throw new Error(error.detail || "Image analysis failed");
    }

    return await response.json();
};


// =====================================================
// AI FILE COMMANDS
// =====================================================

// Interpret command, search the database and prepare an operation preview.
export const resolveFileCommand = async (command) => {
    const response = await fetch(
        `${AI_API_URL}/file-command/resolve`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ command })
        }
    );

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Unable to process file command");
    }

    return data;
};



// Confirm and execute a previously previewed file operation.
export const confirmFileOperation = async (confirmationToken) => {
    const response = await fetch(
        `${AI_API_URL}/file-command/confirm`,
        {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                confirmation_token: confirmationToken
            })
        }
    );

    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.detail || "Unable to confirm file operation");
    }

    return data;
};


