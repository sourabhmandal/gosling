package openai

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/sambhavlabs/gosling/internal/domain/conversation"
	"github.com/sambhavlabs/gosling/internal/domain/provider"
)

// Client is an OpenAI-compatible REST API client implementing provider.Provider.
type Client struct {
	baseURL    string
	apiKey     string
	httpClient *http.Client
}

// Option configures the Client.
type Option func(*Client)

// WithHTTPClient sets a custom http.Client.
func WithHTTPClient(client *http.Client) Option {
	return func(c *Client) {
		c.httpClient = client
	}
}

// NewClient initializes a new OpenAI-compatible Provider.
func NewClient(baseURL, apiKey string, opts ...Option) *Client {
	baseURL = strings.TrimRight(baseURL, "/")
	if !strings.HasSuffix(baseURL, "/v1") && !strings.Contains(baseURL, "/v1/") {
		baseURL = baseURL + "/v1"
	}

	c := &Client{
		baseURL: baseURL,
		apiKey:  apiKey,
		httpClient: &http.Client{
			Timeout: 120 * time.Second,
		},
	}

	for _, opt := range opts {
		opt(c)
	}

	return c
}

// Name returns the provider identifier.
func (c *Client) Name() string {
	return "openai-compatible"
}

// ChatCompletion executes a non-streaming chat completion.
func (c *Client) ChatCompletion(ctx context.Context, req provider.CompletionRequest) (*provider.CompletionResponse, error) {
	req.Stream = false
	dto := toRequestDTO(req)

	bodyBytes, err := json.Marshal(dto)
	if err != nil {
		return nil, fmt.Errorf("failed to marshal request: %w", err)
	}

	endpoint := fmt.Sprintf("%s/chat/completions", c.baseURL)
	httpReq, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(bodyBytes))
	if err != nil {
		return nil, fmt.Errorf("failed to create http request: %w", err)
	}

	c.setHeaders(httpReq)

	httpResp, err := c.httpClient.Do(httpReq)
	if err != nil {
		return nil, fmt.Errorf("http request failed: %w", err)
	}
	defer httpResp.Body.Close()

	if httpResp.StatusCode < 200 || httpResp.StatusCode >= 300 {
		respBody, _ := io.ReadAll(httpResp.Body)
		return nil, fmt.Errorf("api error (status %d): %s", httpResp.StatusCode, string(respBody))
	}

	var respDTO chatCompletionResponseDTO
	if err := json.NewDecoder(httpResp.Body).Decode(&respDTO); err != nil {
		return nil, fmt.Errorf("failed to decode response JSON: %w", err)
	}

	if len(respDTO.Choices) == 0 {
		return nil, errors.New("no choices returned by LLM")
	}

	return fromResponseDTO(&respDTO), nil
}

// StreamCompletion streams tokens and tool call deltas in real-time.
func (c *Client) StreamCompletion(ctx context.Context, req provider.CompletionRequest, handler provider.StreamHandler) (*provider.CompletionResponse, error) {
	req.Stream = true
	dto := toRequestDTO(req)

	bodyBytes, err := json.Marshal(dto)
	if err != nil {
		return nil, fmt.Errorf("failed to marshal request: %w", err)
	}

	endpoint := fmt.Sprintf("%s/chat/completions", c.baseURL)
	httpReq, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(bodyBytes))
	if err != nil {
		return nil, fmt.Errorf("failed to create http request: %w", err)
	}

	c.setHeaders(httpReq)
	httpReq.Header.Set("Accept", "text/event-stream")

	httpResp, err := c.httpClient.Do(httpReq)
	if err != nil {
		return nil, fmt.Errorf("streaming http request failed: %w", err)
	}
	defer httpResp.Body.Close()

	if httpResp.StatusCode < 200 || httpResp.StatusCode >= 300 {
		respBody, _ := io.ReadAll(httpResp.Body)
		return nil, fmt.Errorf("api stream error (status %d): %s", httpResp.StatusCode, string(respBody))
	}

	scanner := newSSEScanner(httpResp.Body)

	var (
		accumulatedContent strings.Builder
		toolCallsMap       = make(map[int]*conversation.ToolCall)
		finalFinishReason  provider.FinishReason
		responseID         string
		modelName          string
	)

	for {
		select {
		case <-ctx.Done():
			return nil, ctx.Err()
		default:
		}

		payload, err := scanner.Next()
		if err != nil {
			if errors.Is(err, io.EOF) {
				break
			}
			return nil, fmt.Errorf("error reading sse stream: %w", err)
		}

		var chunkDTO chatCompletionChunkDTO
		if err := json.Unmarshal(payload, &chunkDTO); err != nil {
			// Skip unparseable chunk lines
			continue
		}

		responseID = chunkDTO.ID
		modelName = chunkDTO.Model

		if len(chunkDTO.Choices) == 0 {
			continue
		}

		choice := chunkDTO.Choices[0]
		if choice.FinishReason != nil && *choice.FinishReason != "" {
			finalFinishReason = provider.FinishReason(*choice.FinishReason)
		}

		delta := choice.Delta
		accumulatedContent.WriteString(delta.Content)

		// Accumulate tool call fragments
		var chunkToolCalls []conversation.ToolCall
		for _, tc := range delta.ToolCalls {
			existing, exists := toolCallsMap[tc.Index]
			if !exists {
				existing = &conversation.ToolCall{
					ID:   tc.ID,
					Type: tc.Type,
					Name: tc.Function.Name,
				}
				toolCallsMap[tc.Index] = existing
			}
			if tc.ID != "" {
				existing.ID = tc.ID
			}
			if tc.Type != "" {
				existing.Type = tc.Type
			}
			if tc.Function.Name != "" {
				existing.Name = tc.Function.Name
			}
			existing.Arguments += tc.Function.Arguments

			chunkToolCalls = append(chunkToolCalls, *existing)
		}

		if handler != nil {
			chunk := provider.StreamChunk{
				ID:           chunkDTO.ID,
				DeltaContent: delta.Content,
				ToolCalls:    chunkToolCalls,
				FinishReason: finalFinishReason,
			}
			if err := handler(chunk); err != nil {
				return nil, err
			}
		}
	}

	// Build assembled tool calls slice
	var toolCalls []conversation.ToolCall
	for i := 0; i < len(toolCallsMap); i++ {
		if tc, ok := toolCallsMap[i]; ok {
			toolCalls = append(toolCalls, *tc)
		}
	}

	if finalFinishReason == "" {
		if len(toolCalls) > 0 {
			finalFinishReason = provider.FinishReasonToolCalls
		} else {
			finalFinishReason = provider.FinishReasonStop
		}
	}

	finalMessage := conversation.NewAssistantMessage(
		responseID,
		accumulatedContent.String(),
		toolCalls,
	)

	return &provider.CompletionResponse{
		ID:           responseID,
		Model:        modelName,
		Message:      finalMessage,
		FinishReason: finalFinishReason,
	}, nil
}

func (c *Client) setHeaders(req *http.Request) {
	req.Header.Set("Content-Type", "application/json")
	if c.apiKey != "" {
		req.Header.Set("Authorization", fmt.Sprintf("Bearer %s", c.apiKey))
	}
}

func toRequestDTO(req provider.CompletionRequest) chatCompletionRequestDTO {
	dto := chatCompletionRequestDTO{
		Model:       req.Model,
		Temperature: req.Temperature,
		MaxTokens:   req.MaxTokens,
		Stream:      req.Stream,
		Messages:    make([]messageDTO, 0, len(req.Messages)),
	}

	for _, m := range req.Messages {
		contentStr := m.Content
		mDTO := messageDTO{
			Role:    string(m.Role),
			Content: &contentStr,
		}

		if len(m.ToolCalls) > 0 {
			for _, tc := range m.ToolCalls {
				mDTO.ToolCalls = append(mDTO.ToolCalls, toolCallDTO{
					ID:   tc.ID,
					Type: "function",
					Function: toolCallFunctionDTO{
						Name:      tc.Name,
						Arguments: tc.Arguments,
					},
				})
			}
		}

		if m.Role == conversation.RoleTool && m.ToolResult != nil {
			mDTO.ToolCallID = m.ToolResult.ToolCallID
		}

		dto.Messages = append(dto.Messages, mDTO)
	}

	if len(req.Tools) > 0 {
		for _, t := range req.Tools {
			dto.Tools = append(dto.Tools, toolDTO{
				Type: t.Type,
				Function: functionDefDTO{
					Name:        t.Function.Name,
					Description: t.Function.Description,
					Parameters:  t.Function.Parameters,
				},
			})
		}
	}

	return dto
}

func fromResponseDTO(dto *chatCompletionResponseDTO) *provider.CompletionResponse {
	choice := dto.Choices[0]
	var toolCalls []conversation.ToolCall

	for _, tc := range choice.Message.ToolCalls {
		toolCalls = append(toolCalls, conversation.ToolCall{
			ID:        tc.ID,
			Type:      tc.Type,
			Name:      tc.Function.Name,
			Arguments: tc.Function.Arguments,
		})
	}

	content := ""
	if choice.Message.Content != nil {
		content = *choice.Message.Content
	}

	msg := conversation.NewAssistantMessage(dto.ID, content, toolCalls)

	usage := provider.TokenUsage{}
	if dto.Usage != nil {
		usage = provider.TokenUsage{
			PromptTokens:     dto.Usage.PromptTokens,
			CompletionTokens: dto.Usage.CompletionTokens,
			TotalTokens:      dto.Usage.TotalTokens,
		}
	}

	return &provider.CompletionResponse{
		ID:           dto.ID,
		Model:        dto.Model,
		Message:      msg,
		FinishReason: provider.FinishReason(choice.FinishReason),
		Usage:        usage,
	}
}
