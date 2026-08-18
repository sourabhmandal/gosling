package openai

// chatCompletionRequestDTO defines the OpenAI REST API request payload.
type chatCompletionRequestDTO struct {
	Model       string       `json:"model"`
	Messages    []messageDTO `json:"messages"`
	Tools       []toolDTO    `json:"tools,omitempty"`
	Temperature *float64     `json:"temperature,omitempty"`
	MaxTokens   *int         `json:"max_tokens,omitempty"`
	Stream      bool         `json:"stream,omitempty"`
}

type messageDTO struct {
	Role       string        `json:"role"`
	Content    *string       `json:"content"`
	ToolCalls  []toolCallDTO `json:"tool_calls,omitempty"`
	ToolCallID string        `json:"tool_call_id,omitempty"`
}

type toolDTO struct {
	Type     string              `json:"type"`
	Function functionDefDTO      `json:"function"`
}

type functionDefDTO struct {
	Name        string         `json:"name"`
	Description string         `json:"description"`
	Parameters  map[string]any `json:"parameters"`
}

type toolCallDTO struct {
	ID       string              `json:"id"`
	Type     string              `json:"type"`
	Function toolCallFunctionDTO `json:"function"`
}

type toolCallFunctionDTO struct {
	Name      string `json:"name"`
	Arguments string `json:"arguments"`
}

// chatCompletionResponseDTO defines the OpenAI REST API response payload.
type chatCompletionResponseDTO struct {
	ID      string      `json:"id"`
	Object  string      `json:"object"`
	Created int64       `json:"created"`
	Model   string      `json:"model"`
	Choices []choiceDTO `json:"choices"`
	Usage   *usageDTO   `json:"usage,omitempty"`
}

type choiceDTO struct {
	Index        int        `json:"index"`
	Message      messageDTO `json:"message"`
	FinishReason string     `json:"finish_reason"`
}

type usageDTO struct {
	PromptTokens     int `json:"prompt_tokens"`
	CompletionTokens int `json:"completion_tokens"`
	TotalTokens      int `json:"total_tokens"`
}

// chatCompletionChunkDTO defines the SSE delta streaming payload.
type chatCompletionChunkDTO struct {
	ID      string            `json:"id"`
	Object  string            `json:"object"`
	Created int64             `json:"created"`
	Model   string            `json:"model"`
	Choices []chunkChoiceDTO  `json:"choices"`
}

type chunkChoiceDTO struct {
	Index        int             `json:"index"`
	Delta        chunkDeltaDTO   `json:"delta"`
	FinishReason *string         `json:"finish_reason,omitempty"`
}

type chunkDeltaDTO struct {
	Role      string              `json:"role,omitempty"`
	Content   string              `json:"content,omitempty"`
	ToolCalls []chunkToolCallDTO  `json:"tool_calls,omitempty"`
}

type chunkToolCallDTO struct {
	Index    int                 `json:"index"`
	ID       string              `json:"id,omitempty"`
	Type     string              `json:"type,omitempty"`
	Function toolCallFunctionDTO `json:"function,omitempty"`
}
