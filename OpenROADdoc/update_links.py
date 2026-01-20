import csv
import os
import re

def update_markdown_files(csv_filename):
    # 1. 读取 CSV 并按文件和行号组织数据
    # 结构: file_updates[filename][line_num] = { target_url: substitution_value }
    file_updates = {}
    
    print(f"正在读取规则文件: {csv_filename} ...")
    
    try:
        with open(csv_filename, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                # 兼容可能存在的 BOM 或列名空格
                row = {k.strip(): v for k, v in row.items() if k}
                
                # 获取关键字段，根据 CSV 实际表头调整
                # 假设表头是: Source File, Line Number, Link Target, Category, Substitution
                src_file = row.get('Source File')
                line_num_str = row.get('Line Number')
                target = row.get('Link Target')
                substitution = row.get('Substitution')
                
                if not src_file or not line_num_str or substitution is None:
                    continue
                    
                line_num = int(line_num_str)
                
                # 初始化嵌套字典
                if src_file not in file_updates:
                    file_updates[src_file] = {}
                if line_num not in file_updates[src_file]:
                    file_updates[src_file][line_num] = {}
                
                # 记录该行的修改规则： 原链接 -> 替换值
                file_updates[src_file][line_num][target] = substitution.strip()
                
    except FileNotFoundError:
        print(f"❌ 错误: 找不到文件 {csv_filename}")
        return
    except Exception as e:
        print(f"❌ 读取 CSV 出错: {e}")
        return

    # 2. 遍历每个文件进行修改
    print(f"开始处理 {len(file_updates)} 个文件...")
    
    # 正则：匹配 markdown 链接 [text](url)，且排除 ! 开头的图片
    link_pattern = re.compile(r'(?<!\!)\[(.*?)\]\((.*?)\)')

    for filename, lines_to_mod in file_updates.items():
        if not os.path.exists(filename):
            print(f"⚠️ 跳过丢失的文件: {filename}")
            continue
            
        try:
            # 读取原始内容
            with open(filename, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            modified_count = 0
            
            # 针对有修改记录的行进行处理
            # 注意：lines 索引从 0 开始，CSV 行号从 1 开始
            for line_idx, rules in lines_to_mod.items():
                list_idx = line_idx - 1
                
                if list_idx < 0 or list_idx >= len(lines):
                    continue
                
                original_line = lines[list_idx]
                
                # 定义替换回调函数
                def replace_match(match):
                    text = match.group(1)
                    url = match.group(2)
                    
                    # 检查该 URL 是否在当前行的规则列表中
                    # 注意：CSV 中的 target 可能并未完全去除首尾空格，这里做精准匹配
                    if url in rules:
                        subst = rules[url]
                        
                        # 规则 0: 不做更改
                        if subst == '0':
                            return match.group(0)
                        
                        # 规则 1: 删除链接，保留文本 (死文本)
                        elif subst == '1':
                            return text
                        
                        # 其他: 替换为新链接
                        else:
                            return f"[{text}]({subst})"
                    
                    # 如果没有规则匹配，保持原样
                    return match.group(0)
                
                # 执行正则替换
                new_line = link_pattern.sub(replace_match, original_line)
                
                if new_line != original_line:
                    lines[list_idx] = new_line
                    modified_count += 1
            
            # 写回文件
            if modified_count > 0:
                with open(filename, 'w', encoding='utf-8') as f:
                    f.writelines(lines)
                print(f"✅ 已更新: {filename} ({modified_count} 处变更)")
            else:
                print(f"➖ 无变更: {filename}")
                
        except Exception as e:
            print(f"❌ 处理文件 {filename} 时出错: {e}")

    print("\n所有操作已完成。")

if __name__ == "__main__":
    # 输入文件名，请确保此文件在当前目录下
    INPUT_FILE = "classified_links1.csv"
    
    # 如果您的文件名不同，请修改上面的 INPUT_FILE 变量
    # 也可以尝试简单的文件名，如 "classified_links1.csv"
    
    if not os.path.exists(INPUT_FILE):
        # 尝试备用文件名（如果用户重命名了）
        fallback = "classified_links1.csv"
        if os.path.exists(fallback):
            INPUT_FILE = fallback
            
    update_markdown_files(INPUT_FILE)