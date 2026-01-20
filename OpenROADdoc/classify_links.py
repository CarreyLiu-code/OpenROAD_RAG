import csv
import os

def classify_link(target):
    """
    根据 Link Target 的内容返回分类名称
    """
    # 4. 对 LICENSE 的引用
    if "LICENSE" in target:
        return "4. License Reference"
    
    # 2. 对当前文档某个标题的引用 (以 # 开头)
    if target.startswith("#"):
        return "2. Same-document Anchor"
    
    # 1. 对其他 md 文档某个标题的引用 (包含 .md#)
    if ".md#" in target:
        return "1. Cross-document Anchor"
        
    # 3. 对源代码或整份文档的引用 (兜底分类)
    # 包含 .tcl, .py, .cpp, .i, .loc 以及不带 # 的 .md 文件
    return "3. File/Source Reference"

def process_links(input_file, output_file):
    print(f"正在读取文件: {input_file} ...")
    data = []
    
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            lines = f.readlines()
            
        start_parsing = False
        for line in lines:
            # 识别表头行，开始解析后续内容
            if "文件名" in line and "|" in line:
                start_parsing = True
                continue
            
            # 跳过表头之前的内容
            if not start_parsing:
                continue
            
            # 跳过分隔线 (如 -------------)
            if set(line.strip()) == {'-'}:
                continue
                
            # 跳过空行
            if not line.strip():
                continue
                
            # 按 | 分割并提取字段
            parts = [p.strip() for p in line.split('|')]
            if len(parts) >= 3:
                source_file = parts[0]
                line_num = parts[1]
                target = parts[2]
                
                # 执行分类
                category = classify_link(target)
                
                data.append({
                    "Source File": source_file,
                    "Line Number": line_num,
                    "Link Target": target,
                    "Category": category
                })
        
        # 按照 Link Target 名称进行排序
        data.sort(key=lambda x: x["Link Target"])
        
        # 写入 CSV 文件
        with open(output_file, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ["Source File", "Line Number", "Link Target", "Category"]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            writer.writeheader()
            for row in data:
                writer.writerow(row)
                
        print(f"✅ 处理完成！共分类 {len(data)} 条链接。")
        print(f"📂 结果已保存至: {output_file}")
        
    except FileNotFoundError:
        print(f"❌ 错误: 找不到文件 '{input_file}'")
    except Exception as e:
        print(f"❌ 发生错误: {e}")

if __name__ == "__main__":
    # 配置输入输出文件名
    INPUT_FILENAME = 'internal_links_report0.txt'  # 输入文件
    OUTPUT_FILENAME = 'classified_links.csv'       # 输出文件
    
    process_links(INPUT_FILENAME, OUTPUT_FILENAME)