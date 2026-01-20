import os
import re

def find_internal_links(root_dir):
    """
    遍历指定目录下的所有 .md 文件，查找内部文档链接。
    排除图片链接 (![]) 和 网络链接 (http://, https://)。
    """
    
    # 正则表达式说明：
    # (?<!\!)      : 负向回顾，确保匹配项前面不是 '!' (排除图片)
    # \[           : 匹配字面量 '['
    # (.*?)        : 捕获组1：链接文本 (非贪婪匹配)
    # \]           : 匹配字面量 ']'
    # \(           : 匹配字面量 '('
    # (.*?)        : 捕获组2：链接地址 (非贪婪匹配)
    # \)           : 匹配字面量 ')'
    link_pattern = re.compile(r'(?<!\!)\[(.*?)\]\((.*?)\)')
    
    found_links = []

    print(f"正在扫描目录: {root_dir} ...\n")

    # 遍历目录
    for dirpath, _, filenames in os.walk(root_dir):
        for filename in filenames:
            if filename.endswith('.md'):
                file_path = os.path.join(dirpath, filename)
                
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                        
                    for line_idx, line in enumerate(lines, start=1):
                        # 查找当前行所有匹配项
                        matches = link_pattern.findall(line)
                        
                        for text, target in matches:
                            target = target.strip()
                            
                            # 过滤条件1: 排除空链接
                            if not target:
                                continue
                                
                            # 过滤条件2: 排除网络链接 (http/https) 和 邮件链接 (mailto)
                            if target.startswith(('http://', 'https://', 'www.', 'mailto:')):
                                continue
                            
                            # 记录结果
                            # 相对路径显示优化
                            rel_file_path = os.path.relpath(file_path, root_dir)
                            
                            found_links.append({
                                'file': rel_file_path,
                                'line': line_idx,
                                'text': text,
                                'target': target
                            })
                            
                except Exception as e:
                    print(f"[Error] 无法读取文件 {file_path}: {e}")

    return found_links

def save_report_to_file(links, output_filename):
    """
    将扫描结果写入指定的 TXT 文件
    """
    try:
        with open(output_filename, 'w', encoding='utf-8') as f:
            # 写入标题
            f.write(f"{'文件名':<50} | {'行号':<6} | {'链接地址 (Target)':<40}\n")
            f.write("-" * 110 + "\n")
            
            for item in links:
                # 截断过长的文件名以便显示美观
                fname = item['file']
                if len(fname) > 48:
                    fname = "..." + fname[-45:]
                
                # 写入行
                line_str = f"{fname:<50} | {item['line']:<6} | {item['target']}\n"
                f.write(line_str)
        
        print(f"✅ 成功导出报告至文件: {os.path.abspath(output_filename)}")
        
    except Exception as e:
        print(f"❌ 写入文件失败: {e}")

if __name__ == "__main__":
    # ================= 配置区域 =================
    # 1. 您的 MD 文档根目录
    target_directory = r"C:\Users\CarreyLiu\OneDrive\Study\OpenROAD_RAG\OpenROADdoc" 
    
    # 2. 输出结果的文件名
    output_file = "internal_links_report1.txt"
    # ===========================================

    if os.path.exists(target_directory):
        links = find_internal_links(target_directory)
        
        if links:
            # 同时也打印到控制台，方便查看
            print(f"{'文件名':<50} | {'行号':<6} | {'链接地址 (Target)':<40}")
            print("-" * 110)
            for item in links:
                fname = item['file']
                if len(fname) > 48: fname = "..." + fname[-45:]
                print(f"{fname:<50} | {item['line']:<6} | {item['target']}")
            
            print(f"\n共找到 {len(links)} 个内部引用链接。")
            
            # 保存到文件
            save_report_to_file(links, output_file)
        else:
            print("未发现内部文档引用链接。")
            
    else:
        print(f"错误: 目录 '{target_directory}' 不存在。")