
import re

from nltk.stem import PorterStemmer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from services.text_extractor import extract_text
from services.text_chunker import split_text_into_chunks


# Initialize the stemmer
stemmer = PorterStemmer()


# Convert words into their root forms
def preprocess_text(text: str) -> list[str]:

    words = re.findall(r"\b[a-zA-Z0-9]+\b", text.lower())

    processed_words = [
        stemmer.stem(word)
        for word in words
    ]

    return processed_words


def retrieve_relevant_chunks(
    file_path: str,
    question: str,
    top_k: int = 3,
    document_text: str | None = None
) -> list[str]:

    # Step 1: Use supplied content or extract document text
    if document_text is None:
        document_text = extract_text(file_path)

    # Step 2: Divide text into chunks
    chunks = split_text_into_chunks(
        document_text,
        chunk_size=1000,
        overlap=150
    )

    if not chunks:
        return []

    # Step 3: Create TF-IDF vectors
    try:
        vectorizer = TfidfVectorizer(
            tokenizer=preprocess_text,
            token_pattern=None,
            lowercase=False
        )

        vectors = vectorizer.fit_transform(
            chunks + [question]
        )

        # Step 4: Separate question and document vectors
        question_vector = vectors[-1]
        chunk_vectors = vectors[:-1]

        # Step 5: Calculate cosine similarity
        similarities = cosine_similarity(
            question_vector,
            chunk_vectors
        ).flatten()

        # Step 6: Rank chunks
        ranked_indices = similarities.argsort()[::-1]

        relevant_chunks = [
            chunks[index]
            for index in ranked_indices[:top_k]
            if similarities[index] > 0
        ]

        return relevant_chunks

    except ValueError:
        # Fallback when TF-IDF cannot build a vocabulary
        return chunks[:top_k]
