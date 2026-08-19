package apicall

import (
	"github.com/sambhavlabs/gosling/internal/infrastructure/provider/openai"
)

// Client is an alias to the infrastructure OpenAI provider client.
type Client = openai.Client

// NewClient creates a new OpenAI provider client.
func NewClient(baseURL, apiKey string) *openai.Client {
	return openai.NewClient(baseURL, apiKey)
}
