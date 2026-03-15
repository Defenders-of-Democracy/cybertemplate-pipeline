#!/bin/bash
# Install CyberTemplate Investigation Plugin for Claude Code

CLAUDE_DIR="${HOME}/.claude"

echo "Installing CyberTemplate plugin..."

# Skills
for skill in skills/*/; do
    name=$(basename "$skill")
    dest="$CLAUDE_DIR/skills/$name"
    mkdir -p "$dest"
    cp -r "$skill"* "$dest/"
    echo "  Installed skill: $name"
done

# Agents
mkdir -p "$CLAUDE_DIR/agents"
for agent in agents/*.md; do
    cp "$agent" "$CLAUDE_DIR/agents/"
    echo "  Installed agent: $(basename "$agent")"
done

echo ""
echo "Done! Available commands:"
echo "  /data-ingest    — Full ingestion pipeline"
echo "  /stat           — Statistical analysis"
echo "  /vision-ingest  — Video frame extraction"
echo "  /workflows      — Pipeline reference"
