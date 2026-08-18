package openai_test

import (
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/provider"
	"github.com/sambhavlabs/gosling/internal/infrastructure/provider/openai"
)

func TestClient_ChatCompletion(t *testing.T) {
	ts := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" {
			t.Errorf("unexpected path: %s", r.URL.Path)
		}
		if r.Header.Get("Authorization") != "Bearer test-key" {
			t.Errorf("unexpected auth header: %s", r.Header.Get("Authorization"))
		}

		w.Header().Set("Content-Type", "application/json")
		fmt.Fprintln(w, `{
			"id": "chatcmpl-123",
			"object": "chat.completion",
			"created": 1677652288,
			"model": "gpt-4o",
			"choices": [{
				"index": 0,
				"message": {
					"role": "assistant",
					"content": "Hello there! How can I help you today?"
				},
				"finish_reason": "stop"
			}],
			"usage": {
				"prompt_tokens": 9,
				"completion_tokens": 12,
				"total_tokens": 21
			}
		}`)
	}))
	defer ts.Close()

	client := openai.NewClient(ts.URL, "test-key")

	req := provider.CompletionRequest{
		Model: "gpt-4o",
		Messages: []conversation.Message{
			{Role: conversation.RoleUser, Content: "Hi"},
		},
	}

	resp, err := client.ChatCompletion(context.Background(), req)
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}

	if resp.ID != "chatcmpl-123" {
		t.Errorf("expected ID chatcmpl-123, got %s", resp.ID)
	}
	if resp.Message.Content != "Hello there! How can I help you today?" {
		t.Errorf("unexpected message content: %s", resp.Message.Content)
	}
	if resp.FinishReason != provider.FinishReasonStop {
		t.Errorf("expected finish reason stop, got %s", resp.FinishReason)
	}
}

func TestClient_StreamCompletion(t *testing.T) {
	ts := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/event-stream")
		flusher, ok := w.(http.Flusher)
		if !ok {
			t.Fatal("expected flusher")
		}

		chunks := []string{
			`data: {"id":"chatcmpl-123","model":"gpt-4o","choices":[{"index":0,"delta":{"role":"assistant","content":"Hello"},"finish_reason":null}]}`,
			`data: {"id":"chatcmpl-123","model":"gpt-4o","choices":[{"index":0,"delta":{"content":" World"},"finish_reason":null}]}`,
			`data: {"id":"chatcmpl-123","model":"gpt-4o","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}`,
			`data: [DONE]`,
		}

		for _, chunk := range chunks {
			fmt.Fprintf(w, "%s\n\n", chunk)
			flusher.Flush()
		}
	}))
	defer ts.Close()

	client := openai.NewClient(ts.URL, "test-key")

	req := provider.CompletionRequest{
		Model: "gpt-4o",
		Messages: []conversation.Message{
			{Role: conversation.RoleUser, Content: "Hi"},
		},
	}

	var streamedText string
	resp, err := client.StreamCompletion(context.Background(), req, func(chunk provider.StreamChunk) error {
		streamedText += chunk.DeltaContent
		return nil
	})

	if err != nil {
		t.Fatalf("unexpected error streaming: %v", err)
	}

	if streamedText != "Hello World" {
		t.Errorf("expected streamed text 'Hello World', got '%s'", streamedText)
	}
	if resp.Message.Content != "Hello World" {
		t.Errorf("expected final message 'Hello World', got '%s'", resp.Message.Content)
	}
	if resp.FinishReason != provider.FinishReasonStop {
		t.Errorf("expected finish reason stop, got %s", resp.FinishReason)
	}
}
