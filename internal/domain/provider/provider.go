package provider

import (
	"context"
)

// Provider is the domain port for communicating with Large Language Models.
type Provider interface {
	// Name returns the provider name (e.g. "openai", "lm-studio", "ollama", "anthropic").
	Name() string
	// ChatCompletion generates a non-streaming completion.
	ChatCompletion(ctx context.Context, req CompletionRequest) (*CompletionResponse, error)
	// StreamCompletion streams tokens and tool call deltas in real-time.
	StreamCompletion(ctx context.Context, req CompletionRequest, handler StreamHandler) (*CompletionResponse, error)
}
