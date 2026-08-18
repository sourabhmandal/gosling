package config

import (
	"os"
	"strconv"
)

const (
	DefaultBaseURL            = "http://localhost:1234/v1"
	DefaultModel              = "local-model"
	DefaultTemperature        = 0.7
	DefaultSyscheckReportPath = "context/system_resources.md"
	DefaultMaxIterations      = 10
	DefaultSystemPrompt       = "You are Gosling, a versatile AI coding assistant harness for developer tools, data pipelines, SQL, and terminal workflows. Be precise, actionable, and helpful. Use available tools when requested or needed."
)

// Config encapsulates the application configuration settings.
type Config struct {
	BaseURL            string  `json:"base_url"`
	APIKey             string  `json:"api_key"`
	Model              string  `json:"model"`
	Temperature        float64 `json:"temperature"`
	SyscheckReportPath string  `json:"syscheck_report_path"`
	SystemPrompt       string  `json:"system_prompt"`
	MaxIterations      int     `json:"max_iterations"`
}

// LoadFromEnv loads configuration using environment variables with sensible defaults.
func LoadFromEnv() Config {
	cfg := Config{
		BaseURL:            getEnvDefault("GOSLING_BASE_URL", getEnvDefault("OPENAI_BASE_URL", DefaultBaseURL)),
		APIKey:             getEnvDefault("GOSLING_API_KEY", getEnvDefault("OPENAI_API_KEY", "lm-studio")),
		Model:              getEnvDefault("GOSLING_MODEL", getEnvDefault("OPENAI_MODEL", DefaultModel)),
		Temperature:        getEnvFloatDefault("GOSLING_TEMPERATURE", DefaultTemperature),
		SyscheckReportPath: getEnvDefault("GOSLING_SYSCHECK_PATH", DefaultSyscheckReportPath),
		SystemPrompt:       getEnvDefault("GOSLING_SYSTEM_PROMPT", DefaultSystemPrompt),
		MaxIterations:      getEnvIntDefault("GOSLING_MAX_ITERATIONS", DefaultMaxIterations),
	}

	return cfg
}

func getEnvDefault(key, fallback string) string {
	if val := os.Getenv(key); val != "" {
		return val
	}
	return fallback
}

func getEnvFloatDefault(key string, fallback float64) float64 {
	if val := os.Getenv(key); val != "" {
		if f, err := strconv.ParseFloat(val, 64); err == nil {
			return f
		}
	}
	return fallback
}

func getEnvIntDefault(key string, fallback int) int {
	if val := os.Getenv(key); val != "" {
		if i, err := strconv.Atoi(val); err == nil {
			return i
		}
	}
	return fallback
}
