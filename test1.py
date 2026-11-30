import random
import json
import re

def shuffle_quiz_options(questions_data):
    """
    随机打乱试题选项并修正答案
    :param questions_data: 包含试题字典的列表 (List[Dict])
    :return: 处理后的试题列表
    """
    # 定义选项标签
    labels = ["A", "B", "C", "D"]
    
    # 遍历每一道题
    for q in questions_data:
        original_options = q.get("options", [])
        original_answer = q.get("answer", "").strip()
        
        # 提取答案标签（支持 "A" 或 "A. 内容" 格式）
        match = re.match(r'^([A-D])', original_answer.upper())
        if match:
            original_answer_label = match.group(1)
        else:
            original_answer_label = original_answer.upper()
        
        # 1. 解析原始数据：分离"标签"和"内容"
        clean_option_texts = []
        correct_content = ""
        
        # 检查答案是否有效
        if not original_answer_label or original_answer_label not in labels:
            continue
        
        for opt_str in original_options:
            # 使用正则提取标签和内容
            # 匹配规则：行首 + 单个字母 + 可选空格 + 点/顿号 + 可选空格
            match = re.match(r'^([A-D])\s*[.、．]\s*(.+)$', opt_str.strip())
            if match:
                option_label = match.group(1)
                content = match.group(2).strip()
                clean_option_texts.append(content)
                
                # 如果这个选项的标签等于答案标签，记录内容
                if option_label == original_answer_label:
                    correct_content = content
            else:
                # 如果没有标签，直接添加内容
                clean_option_texts.append(opt_str.strip())
        
        # 2. 随机打乱纯文本内容的顺序
        random.shuffle(clean_option_texts)
        
        # 3. 重组选项并找到新的答案标签
        new_options = []
        new_answer_label = ""
        
        for idx, content in enumerate(clean_option_texts):
            # 赋予新的标签 (0->A, 1->B...)
            current_label = labels[idx]
            # 重新拼接成 "A. 内容" 的格式
            new_options.append(f"{current_label}. {content}")
            
            # 如果这段文字是之前的正确答案，记录下新的标签
            if content == correct_content:
                new_answer_label = current_label
        
        # 4. 更新原字典
        q["options"] = new_options
        q["answer"] = new_answer_label

    return questions_data




def main(arg1: str, arg2: str, arg3: str, arg4: int) -> dict:
    try:
        result = json.loads(arg1) + json.loads(arg2)
    except:
        result = []

    retry_result = json.dumps(result, ensure_ascii=False) if result else arg2
    if arg4 and arg4 > 0:
        result = retry_result
    else:
        result = arg3

    result = json.loads(result)
    result = shuffle_quiz_options(result)
    result = json.dumps(result, ensure_ascii=False)

    return {
        "result": result,
    }

def test_main():
    query = [{"type": "single_choice", "question": "根据天气、担当区段、担当列车种类、担当车型、列车编组、运行揭示及有关安全注意事项等，做好安全预想，制订安全措施，并记录在________。", "options": ["A. 司机手账", "B. 运行日志", "C. 安全手册", "D. 值班记录"], "answer": "A. 司机手账", "analysis": "根据资料，司机需要在司机手账中记录安全预想和措施。", "level": "简单", "score": "8"}, {"type": "single_choice", "question": "在无派班室的异地点出勤，或使用异地出退勤系统出勤的，由________制定出退勤办法。", "options": ["A. 机务段", "B. 车站", "C. 调度中心", "D. 安全部门"], "answer": "A. 机务段", "analysis": "根据资料，机务段负责制定出退勤办法。", "level": "简单", "score": "7"}, {"type": "single_choice", "question": "领取无线对讲设备、铁路数字移动通信系统（简称GSM-R，下同）手持终端（GSM-R区段携带）、________等备品，确认良好。", "options": ["A. EOAS转储卡", "B. LKJ数据卡", "C. 列车时刻表", "D. 运行揭示"], "answer": "A. EOAS转储卡", "analysis": "根据资料，司机需要领取EOAS转储卡等备品。", "level": "简单", "score": "8"}, {"type": "single_choice", "question": "办理运行揭示和IC卡交付手续时，对揭示内容和IC卡数据录入情况，必须实行出勤机班与机车调度员________的签认把关制度。", "options": ["A. 双审核、双确认", "B. 单人审核", "C. 三方确认", "D. 自我检查"], "answer": "A. 双审核、双确认", "analysis": "根据资料，必须实行双审核、双确认的签认把关制度。", "level": "简单", "score": "9"}, {"type": "single_choice", "question": "听取机车调度员（或坐岗运用干部）的出乘指导，将填记好的________交派班室调度员（出勤）审核、签认。", "options": ["A. 司机手账", "B. 运行日志", "C. 安全手册", "D. 值班记录"], "answer": "A. 司机手账", "analysis": "根据资料，司机需要将填记好的司机手账交派班室调度员审核、签认。", "level": "简单", "score": "8"}, {"type": "single_choice", "question": "根据公布的出勤时间，机班全员准时到达派班室（出勤点）出勤，到出勤机车调度员处报到，交验________，接受指纹影像识别、酒精含量及身体机能测试。", "options": ["A. 证件", "B. 工作服", "C. 手机", "D. 铁路机车车辆驾驶证"], "answer": "A. 证件", "analysis": "根据资料，机班全员需要交验证件。", "level": "困难", "score": "9"}, {"type": "single_choice", "question": "在LKJ临时数据文件检验设备或联网的自主出退勤设备上核对写入IC卡的数据文件条数和命令号，并与交付揭示勾划的运行揭示逐条________。", "options": ["A. 核对", "B. 确认", "C. 记录", "D. 复印"], "answer": "A. 核对", "analysis": "根据资料，需要逐条核对。", "level": "困难", "score": "8"}, {"type": "single_choice", "question": "在模拟运行测试设备（或IC卡LKJ临时数据文件核对装置）上核对写入IC卡的数据文件条数和命令号，并与交付揭示勾划的运行揭示逐条________。", "options": ["A. 核对", "B. 确认", "C. 记录", "D. 复印"], "answer": "A. 核对", "analysis": "根据资料，需要逐条核对。", "level": "困难", "score": "8"}, {"type": "single_choice", "question": "对信号、联锁、闭塞停用以及变更列车径路等重要施工，应在阅读并正确理解《施工行车安全明示图》的基础上，熟练掌握行车办法、ATP及________操作方法和安全注意事项。", "options": ["A. LKJ", "B. ATP", "C. GSM-R", "D. EOAS"], "answer": "A. LKJ", "analysis": "根据资料，需要掌握LKJ操作方法。", "level": "困难", "score": "9"}, {"type": "single_choice", "question": "认真阅读上级有关命令、通报、要求等，签认记名式传达表。根据天气、担当区段、担当列车种类、担当车型、列车编组、运行揭示及有关安全注意事项等，做好安全预想，制订安全措施，并记录在________。", "options": ["A. 司机手账", "B. 运行日志", "C. 安全手册", "D. 值班记录"], "answer": "A. 司机手账", "analysis": "根据资料，司机需要在司机手账中记录安全预想和措施。", "level": "困难", "score": "8"}]
    result = shuffle_quiz_options(query)
    print(result)

test_main()
