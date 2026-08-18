package openai

import (
	"bufio"
	"bytes"
	"io"
)

// sseScanner scans lines from an SSE stream and extracts "data: ..." payloads.
type sseScanner struct {
	reader *bufio.Reader
}

func newSSEScanner(r io.Reader) *sseScanner {
	return &sseScanner{
		reader: bufio.NewReader(r),
	}
}

// Next reads the next data payload from the event stream.
// Returns io.EOF when stream terminates or when "[DONE]" is received.
func (s *sseScanner) Next() ([]byte, error) {
	for {
		line, err := s.reader.ReadBytes('\n')
		if err != nil {
			if len(line) > 0 {
				line = bytes.TrimSpace(line)
				if bytes.HasPrefix(line, []byte("data: ")) {
					payload := bytes.TrimPrefix(line, []byte("data: "))
					if bytes.Equal(payload, []byte("[DONE]")) {
						return nil, io.EOF
					}
					return payload, nil
				}
			}
			return nil, err
		}

		line = bytes.TrimSpace(line)
		if len(line) == 0 || bytes.HasPrefix(line, []byte(":")) {
			// keepalive or comment line, continue reading
			continue
		}

		if bytes.HasPrefix(line, []byte("data: ")) {
			payload := bytes.TrimPrefix(line, []byte("data: "))
			if bytes.Equal(payload, []byte("[DONE]")) {
				return nil, io.EOF
			}
			return payload, nil
		}
	}
}
