#!/bin/bash

# ================= 配置区域 =================
# API 设置
API_KEY="stpmj/4hRawPjQCf0fk70W6HnObgXtkonX3qHCCNsPc="
API_URL="http://dsr1.sii.edu.cn/v1/chat/completions"
MODEL_NAME="Deepseek-R1-0528-671B-64k"

# 文件夹设置
INPUT_DIR="./OpenROADdoc"
OUTPUT_DIR="./output_json"
SYSTEM_PROMPT_FILE="./SystemPrompt.md"

# 确保输出目录存在
mkdir -p "$OUTPUT_DIR"

# 检查 System Prompt 文件是否存在
if [ ! -f "$SYSTEM_PROMPT_FILE" ]; then
    echo "错误: 未找到 System Prompt 文件: $SYSTEM_PROMPT_FILE"
    exit 1
fi

# 读取 System Prompt 内容
SYSTEM_PROMPT_CONTENT=$(cat "$SYSTEM_PROMPT_FILE")

# ================= 主逻辑 =================

echo "开始处理文档..."
echo "输入目录: $INPUT_DIR"
echo "输出目录: $OUTPUT_DIR"

# 遍历目录下所有的 .md 文件
for file_path in "$INPUT_DIR"/*.md; do
    # 检查是否真的有 md 文件
    [ -e "$file_path" ] || continue

    filename=$(basename "$file_path")
    echo "--------------------------------------------------"
    echo "正在处理: $filename"

    # 读取当前 MD 文件的内容
    FILE_CONTENT=$(cat "$file_path")

    # 构造 User Content: 包含文件名和原始内容
    # 注意：这里我们不需要手动转义，交给 jq 处理
    USER_CONTENT="Source File ID: $filename\nRaw Markdown Content:\n$FILE_CONTENT"

    # 使用 jq 构造安全的 JSON Payload
    # --arg 传入变量，自动处理特殊字符转义
    JSON_PAYLOAD=$(jq -n \
                  --arg sys_content "$SYSTEM_PROMPT_CONTENT" \
                  --arg user_content "$USER_CONTENT" \
                  --arg model "$MODEL_NAME" \
                  '{
                      "model": $model,
                      "messages": [
                          {"role": "system", "content": $sys_content},
                          {"role": "user", "content": $user_content}
                      ],
                      "Reasoning": "high",
                      "MaxTokens": 8192,
                      "Temperature": 0.1
                  }')

    # 调用 API
    # -s: 静默模式，不显示进度条
    # -w: 结束后输出 HTTP 状态码
    RESPONSE=$(curl -s -w "\n%{http_code}" -X POST "$API_URL" \
        -H "Content-Type: application/json" \
        -H "Authorization: Bearer $API_KEY" \
        -d "$JSON_PAYLOAD")

    # 分离响应体和 HTTP 状态码
    HTTP_BODY=$(echo "$RESPONSE" | sed '$d')
    HTTP_STATUS=$(echo "$RESPONSE" | tail -n 1)

    # 检查请求是否成功
    if [ "$HTTP_STATUS" -eq 200 ]; then
        # 提取 content 内容并保存
        # API 返回的通常是 {"choices": [{"message": {"content": "..."}}]}
        # 我们只提取 content 字段里的 JSON 字符串保存到文件
        EXTRACTED_CONTENT=$(echo "$HTTP_BODY" | jq -r '.choices[0].message.content')
        
        # 将结果写入输出文件 (文件名对应，扩展名改为 .json)
        echo "$EXTRACTED_CONTENT" > "$OUTPUT_DIR/${filename%.md}.json"
        echo "✅ 成功! 结果已保存至: $OUTPUT_DIR/${filename%.md}.json"
    else
        echo "❌ 失败! HTTP状态码: $HTTP_STATUS"
        echo "错误信息: $HTTP_BODY"
        # 记录失败的文件，方便重试
        echo "$filename" >> "$OUTPUT_DIR/failed_files.log"
    fi

    # 稍微暂停一下，避免触发 API 速率限制 (QPS)
    sleep 1
done

echo "--------------------------------------------------"
echo "所有任务处理完成。"