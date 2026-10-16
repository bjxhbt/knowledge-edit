from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.router import api_router
from app.core.config import module_enabled, settings


# ─── 分类字典初始数据 ─────────────────────────────────────────────────

# 顶部分类 → 子类型映射（通用政务文档分类，适用于各政府部门网站数据）
_SUB_TYPE_DATA: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "领导活动": (
        "省部级及以上领导人的调研考察、出席会议、会见座谈等活动报道",
        [
            ("调研考察", "赴基层、企业、高校等地的调研考察"),
            ("出席会议", "出席重要会议、活动、仪式等"),
            ("会见座谈", "会见外宾、企业家、专家学者及召开座谈会"),
            ("批示指示", "对重要工作作出的批示、指示"),
        ],
    ),
    "工作动态": (
        "各地各部门工作推进、成果展示、经验做法等日常工作类信息",
        [
            ("工作推进", "推进/加快/打造/构建/深化等举措类报道"),
            ("成果展示", "成效/突破/新高/完成等成果类报道"),
            ("经验做法", "地方或部门的创新做法、典型经验"),
            ("综合资讯", "不属于以上三类的其他工作动态"),
        ],
    ),
    "会议活动": (
        "论坛、峰会、大会、赛事、培训、交流对接等会议活动类报道",
        [
            ("论坛峰会", "各类论坛、峰会、学术会议等"),
            ("大赛赛事", "创新创业大赛、科技赛事、展演比赛等"),
            ("展览展会", "博览会、展览会、展销会等"),
            ("培训交流", "培训班、交流活动、学术研讨等"),
            ("对接路演", "成果对接会、项目路演、招商推介等"),
        ],
    ),
    "公文": (
        "15种法定公文，即标题含明确文种的正式公文",
        [
            ("决议", "适用于会议讨论通过的重大决策事项"),
            ("决定", "适用于对重要事项作出决策和部署、奖惩有关单位和人员、变更或撤销下级不适当的决定事项"),
            ("命令（令）", "适用于公布行政法规和规章、宣布施行重大强制性措施、批准授予和晋升衔级、嘉奖有关单位和人员"),
            ("公报", "适用于公布重要决定或者重大事项"),
            ("公告", "适用于向国内外宣布重要事项或者法定事项"),
            ("通告", "适用于在一定范围内公布应当遵守或者周知的事项"),
            ("意见", "适用于对重要问题提出见解和处理办法"),
            ("通知", "适用于发布、传达要求下级机关执行和有关单位周知或执行的事项，批转、转发公文"),
            ("通报", "适用于表彰先进、批评错误、传达重要精神和告知重要情况"),
            ("报告", "适用于向上级机关汇报工作、反映情况，回复上级机关的询问"),
            ("请示", "适用于向上级机关请求指示、批准"),
            ("批复", "适用于答复下级机关请示事项"),
            ("议案", "适用于各级人民政府按照法律程序向同级人民代表大会或人民代表大会常务委员会提请审议事项"),
            ("函", "适用于不相隶属机关之间商洽工作、询问和答复问题、请求批准和答复审批事项"),
            ("纪要", "适用于记载会议主要情况和议定事项"),
        ],
    ),
    "政策解读": (
        "对各类政策法规的解读阐释，含图文、答记者问、案例、文字等形式",
        [
            ("图文解读", "通过图表、图解形式直观阐释政策要点"),
            ("答记者问", "以问答形式对政策要点进行阐释和回应社会关切"),
            ("案例解读", "通过典型案例分析来阐释政策的具体适用和效果"),
            ("文字解读", "以文字形式详细说明政策的背景、内容和实施要求"),
        ],
    ),
    "重要文章": (
        "具有重要指导意义的评论、理论文章、白皮书及专题研究报告",
        [
            ("重要评论", "社论、评论员文章、社评等"),
            ("重要理论", "具有重要理论价值和指导意义的学术文章或研究报告"),
            ("白皮书", "政府发布的官方发展状况报告"),
            ("专题报告", "专题调研报告、咨询报告等"),
        ],
    ),
    "法律规章": (
        "各级各类具有法律效力的规范性文件，含法律、行政法规、部门规章、地方法规、党内法规",
        [
            ("法律", "全国人大及其常委会制定的法律"),
            ("行政法规", "国务院制定的行政法规"),
            ("部门规章", "国务院各部委制定的规章"),
            ("地方法规", "具有地域效力的地方法规"),
            ("党内法规", "准则、条例、规则等党内法规"),
        ],
    ),
    "规范性文件": (
        "行政机关制定的办法、方案、规划、指南等行政规范性文件",
        [
            ("实施方案", "各类试点方案、实施方案、行动计划等"),
            ("管理办法", "管理规定、管理办法、管理细则等"),
            ("规划计划", "中长期规划、年度计划、专项规划等"),
            ("标准指南", "技术标准、工作指南、操作规程等"),
        ],
    ),
}

# 主题大类 → 小类映射
_TOPIC_DATA: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "综合政务": (
        "关于政治方面的事务和国家的管理工作",
        [
            ("政务综合类", "涉及政治事务和国家管理工作中不便归入具体小类的综合性内容"),
            ("方针政策", "政府制订的、宏观的、指导各个领域发展的方针政策"),
            ("中共党务", "关于中国共产党的规章制度、组织机构建设和发展，以及工作职责等相关信息"),
            ("政府工作", "关于政府的规章制度、组织机构建设和发展，以及工作职责等相关信息"),
            ("人大", "关于人民代表大会的规章制度、组织机构建设和发展，以及工作职责的相关信息"),
            ("政协", "政治协商会议的规章制度、组织机构建设和发展，以及工作职责等相关信息"),
            ("法院", "法院系统的规章制度、组织机构建设和发展，以及工作职责等相关信息"),
            ("检察院", "检察院系统的规章制度、组织机构建设和发展，以及工作职责等相关信息"),
            ("机构编制", "关于机构编制的管理、机构体系的当前概况和远景规划"),
            ("领导人", "关于领导人的简历、工作岗位、工作活动、作品等相关信息"),
            ("会议、会务", "会议产生的报告等相关信息，以及会议组织、管理的相关信息"),
            ("重大事件", "有深远影响的事件的相关信息"),
        ],
    ),
    "经济管理": (
        "关于经济的管理、规划、发展概况",
        [
            ("经济管理综合类", "涉及经济管理领域中不便归入具体小类的综合性内容"),
            ("经济发展计划", "关于经济的宏观的发展规划"),
            ("经济管理", "关于经济的宏观管理现状"),
            ("经济体制改革", "关于经济体制改革的管理和规划、发展情况"),
            ("经贸管理", "关于经济贸易的宏观管理和发展调查报告、统计资料"),
            ("统计", "关于统计工作的管理和发展情况"),
            ("物价", "关于物价的管理和调查报告、统计资料，以及物价体系规划"),
            ("工商", "关于市场监督管理和维护公平竞争的市场秩序"),
        ],
    ),
    "国土资源、能源": (
        "土地、水、海洋、石油、天然气、矿藏、电力资源的管理、规划和发展",
        [
            ("国土资源与能源综合类", "涉及国土资源与能源领域中不便归入具体小类的综合性内容"),
            ("土地", "关于土地资源的管理、规划和开发利用情况"),
            ("矿藏", "关于矿产资源的管理、规划和开发利用情况"),
            ("水资源", "关于水资源的管理、规划和开发利用情况"),
            ("海洋", "关于海洋资源的管理、规划和开发利用情况"),
            ("煤炭", "关于煤炭资源的管理、规划和开发利用情况"),
            ("石油", "关于石油、天然气行业生产、经营的规章制度、法律法规、规划和管理"),
            ("燃料、燃气", "关于燃料、燃气行业生产、经营的规章制度、法律法规、规划和管理"),
            ("电力", "关于电力生产和市场经营的规章制度、法律法规、管理机构，以及设施建设和技术发展"),
        ],
    ),
    "工业、交通": (
        "工业、企业、交通运输、邮政及相关领域",
        [
            ("工交综合类", "涉及工业、交通领域中不便归入具体小类的综合性内容"),
            ("工业", "关于工业的规章制度、法律法规、管理机构、体系结构规划和发展"),
            ("企业", "关于企业创建、经营的规章制度、法律法规、管理机构和政府对企业提供的相关服务"),
            ("交通运输", "关于交通运输业的规章制度、法律法规、管理机构、功能服务和设施建设的规划和发展情况"),
        ],
    ),
    "信息产业": (
        "与信息产业内以及相关的行业领域",
        [
            ("信息产业综合类", "涉及信息产业领域中不便归入具体小类的综合性内容"),
            ("通信", "与通信相关的规章制度、法律法规、设施建设、功能服务以及组织机构等"),
            ("计算机", "与计算机相关的研发、生产、销售相关的规章制度、法律法规、技术和标准，以及该行业的市场行情等概况"),
            ("软件", "与软件业相关的规章制度、法律法规、技术标准和发展概况"),
            ("网络", "关于网络的规章制度、法律法规、设施建设规划和发展情况，以及网络的功能服务"),
            ("信息技术、信息系统", "关于信息系统建设的规划和发展情况，信息系统功能服务的开发利用，以及相关的规章制度、法律法规，信息技术的研发"),
            ("邮政", "关于邮政业的规章制度、法律法规、设施建设的规划和发展情况、功能服务的开发利用"),
        ],
    ),
    "城乡建设、环境保护": (
        "关于城乡建设的规划和发展情况，以及环境的监测，环境的保护及其相关领域经济的发展情况",
        [
            ("城乡建设与环境保护综合类", "涉及城乡建设与环境保护领域中不便归入具体小类的综合性内容"),
            ("城乡规划", "关于城乡规划方面的规章制度、法律法规、规划报告"),
            ("城乡建设", "城乡的建设发展情况，包括公共设施建设和园林建设"),
            ("市政工程", "市政建设的发展情况，包括道路、桥梁、隧道等的建设，以及供水、供气方面的建设情况"),
            ("房地产", "关于房地产行业的规章制度、法律法规，以及房地产市场和开发商的调查报告、统计资料等房地产经济方面的信息"),
            ("环境保护、治理", "包括环境保护方面的科学知识、规章制度、法律法规、当前环境概况，以及相关环保经济领域的发展情况"),
            ("环境污染、监测", "关于环境监测的统计报告和技术标准"),
        ],
    ),
    "农业、水利": (
        "关于农业、畜牧业、林业、副业、渔业、水利的规章制度、法律法规、发展规划、统计资料、科学知识、组织机构等",
        [
            ("农业水利综合类", "涉及农业、水利领域中不便归入具体小类的综合性内容"),
            ("农业", "关于农业的规章制度、法律法规、农产品市场、农业组织、农业科技、农业基础设施建设"),
            ("林业", "关于林业的规划、建设情况、规章制度、法律法规、科学技术、组织机构和相关领域经济情况"),
            ("畜牧业", "关于畜牧业的规章制度、法律法规、设施建设、科学技术和相关领域经济发展情况"),
            ("副业", "关于副业发展的规章制度、法律法规、设施建设、科学技术和相关领域的经济发展情况"),
            ("渔业", "关于渔业发展的规章制度、法律法规、科学技术、设施建设和相关领域的经济发展情况"),
            ("水利", "关于水利建设的规划和发展、规章制度、法律法规、科学技术和组织机构"),
        ],
    ),
    "财政": (
        "财政、会计、金融、保险、税务、审计等",
        [
            ("财政综合类", "涉及财政、税务、金融、审计等领域中不便归入具体小类的综合性内容"),
            ("财政", "关于财政的规章制度、法律法规、业务管理、统计资料"),
            ("税务", "关于税务的规章制度、法律法规、理论知识、税务体系建设"),
            ("金融", "关于金融的规章制度、法律法规、理论知识、组织机构、金融经济统计资料"),
            ("保险", "关于保险的规章制度、法律法规、理论知识、组织机构、保险经济统计资料"),
            ("审计", "关于审计的规章制度、法律法规、理论知识、组织机构"),
            ("会计", "关于会计的规章制度、法律法规、组织机构、理论知识和行业发展情况"),
        ],
    ),
    "商业、贸易": (
        "商业指以货币为媒介进行交换从而实现商品流通的经济活动，贸易指买卖的通称",
        [
            ("商贸综合类", "涉及商业、贸易领域中不便归入具体小类的综合性内容"),
            ("国内贸易", "在国内进行的买卖"),
            ("对外贸易", "在国际间进行的买卖"),
            ("物流、仓储", "物资流动、仓库储备"),
            ("海关", "交纳关税和货船报关结关的地方"),
            ("检验、检疫", "检查并验证或为防止传染病蔓延，对可能成为传染源的人员、交通工具、物资等采取隔离观察、消毒等措施"),
        ],
    ),
    "旅游、服务业": (
        "外出游览或为他人提供服侍、帮助的行业",
        [
            ("旅游、服务业综合类", "涉及旅游、服务业领域中不便归入具体小类的综合性内容"),
            ("旅游", "外出游览、观光"),
            ("服务业", "为他人提供服侍这一职业"),
        ],
    ),
    "气象、水文、测绘、地震": (
        "大气现象，自然界中水的变化、运动等的各种现象，测量和地图制图，地壳的天然震动",
        [
            ("气象水文综合类", "涉及气象、水文、测绘、地震领域中不便归入具体小类的综合性内容"),
            ("气象", "大气现象"),
            ("水文", "自然界中水的变化、运动等的各种现象"),
            ("测绘", "测量和地图制图"),
            ("地震", "地壳的天然震动"),
        ],
    ),
    "对外事务": (
        "一个国家在国际关系方面的活动的行政事务、总务",
        [
            ("对外事务综合类", "涉及对外事务领域中不便归入具体小类的综合性内容"),
            ("外交", "一个国家在国际关系方面的活动"),
            ("外事活动", "外交事务、涉外事务方面的活动"),
            ("国际关系", "一个国家与其他各国及其公民之间的关系"),
            ("国际组织", "各国及其公民之间按照一定的目的、任务和形式组成的国际性团体机构"),
            ("国际会议", "各国之间共同议事，并遵循一定的议程，所举行的一种集会"),
        ],
    ),
    "政法、监察": (
        "政治和法律，监督和考察",
        [
            ("政法综合类", "涉及政法、监察领域中不便归入具体小类的综合性内容"),
            ("公安", "社会的公共治安"),
            ("国家安全", "国家的独立、主权、统一和领土完整不受侵犯，国家的政权、政治制度、经济制度和社会秩序不被破坏，国家的荣誉和利益不遭损害"),
            ("监察", "监督考察"),
            ("司法", "行使法律权力"),
        ],
    ),
    "科技、教育": (
        "科技就是科学技术，教育是指培养人才、传播知识的工作",
        [
            ("科教综合类", "涉及科技、教育领域中不便归入具体小类的综合性内容"),
            ("科技管理", "对科学技术研究工作进行管理"),
            ("科研工作", "科学研究工作"),
            ("知识产权", "知识产权是指公民、法人或其他组织对其在科学技术和文学艺术等领域内，主要基于脑力劳动创造完成的智力成果所依法享有的专有权利"),
            ("技术监督", "对劳动生产方面的经验、知识和技巧有权进行检查管理"),
            ("教育", "培养人才、传播知识的工作，主要指学校教育"),
            ("院校管理", "对各类学院、学校进行管理"),
        ],
    ),
    "文化、卫生、体育": (
        "文化、卫生、体育相关的各类事务",
        [
            ("文体综合类", "涉及文化、卫生、体育领域中不便归入具体小类的综合性内容"),
            ("语言文字", "语言是用以表达情意的声音，是人类最重要的交际工具；文字是记录语言的符号，如汉字、拉丁字母"),
            ("文学艺术", "包括文学创作、戏剧、音乐、美术、舞蹈、影视等艺术形式的相关事务和活动"),
            ("文物、考古", "文物是指历代遗留下来的具有历史、艺术价值的东西，考古是指根据古代的遗迹、遗物和文献，研究古代事物"),
            ("新闻出版", "图书、期刊、音像制品、电子出版物、网络出版物、投影片（含缩微制品）等出版业务"),
            ("广播、电影、电视", "广播是指利用无线电或电视信号对大众传播；电影是指表达一个完整主题的、具有连贯的、活动感觉的影像；电视是指利用电子设备传送活动图像的技术"),
            ("医药卫生管理", "对药品生产、流通、医疗器械企业进行管理"),
            ("医疗保健", "治疗人体疾病，保护和增进人体健康"),
            ("计划生育", "通过有效的控制生育的方法来执行制订子女人数和生育间隔时间"),
            ("体育", "一种娱乐消遣活动或需体力、智慧与技巧的比赛或竞技"),
        ],
    ),
    "军事、国防": (
        "军事是指与军队或战争有关的事情；国防是指保卫国家的主权、领土、领海和领空的完整和安全，防御外来的武装侵略和颠覆",
        [
            ("军事国防综合类", "涉及军事、国防领域中不便归入具体小类的综合性内容"),
            ("国防建设", "指为保卫国家的主权，领土、领海和领空的完整和安全，防御外来的武装侵略和颠覆而进行的建设活动"),
            ("军事工作", "与军队或战争有关事宜的工作"),
            ("军队政治工作", "军队政治工作就是要保证革命政党对军队的领导，使军队成为革命政党实现革命目的的工具"),
            ("军事后勤工作", "与军队或战争有关的后方对前方的一切供应工作"),
            ("军事装备工作", "与军队或战争有关的配备工作"),
            ("军事技术", "与军队或战争有关的经验、知识和技巧"),
            ("武警", "武装警察"),
        ],
    ),
    "劳动、人事": (
        "劳动特指劳动就业和社会保障；人事是指关于工作人员的录用、培养、调配、奖罚等工作",
        [
            ("劳动人事综合类", "涉及劳动、人事领域中不便归入具体小类的综合性内容"),
            ("人事工作", "人事是指关于工作人员的录用、培养、调配、奖罚等工作"),
            ("劳动就业", "主要指就业的基本政策、措施、方针、标准、劳动关系调整的基本规则"),
            ("社会保障", "主要指社会保险"),
            ("工资职称", "付给劳动者劳动报酬和科学技术人员等级"),
            ("福利待遇", "生活上的利益和享有的权利及物质报酬"),
        ],
    ),
    "民政、社区": (
        "民政指政府处理的有关人民的行政事务；社区指同一地区人所组成的整体",
        [
            ("民政综合类", "涉及民政、社区领域中不便归入具体小类的综合性内容"),
            ("民政", "政府处理的有关人民的行政事务"),
            ("社区", "同一地区人所组成的整体"),
        ],
    ),
    "文秘、行政": (
        "文秘指处理文书文件类秘书；行政指企事业、各种社会团体等的内部管理",
        [
            ("文秘行政综合类", "涉及文秘、行政领域中不便归入具体小类的综合性内容"),
            ("文秘工作", "处理文书、文件类的工作"),
            ("文种", "能概括的表明每一种公文性质、用途的统一规范称谓"),
            ("机要、保密", "重要而机密、保守秘密"),
            ("档案", "国家机构、社会组织以及个人从事政治、军事、经济、科学、技术、文化、宗教等活动直接形成的对国家和社会有保存价值的各种文字、图表、声像等不同形式的历史记录"),
            ("信访工作", "接受和处理群众通过信函或面谈方式反映问题的工作"),
            ("行政事务", "政府机关、企事业、各种社会团体等的内部执行管理的杂务"),
        ],
    ),
    "综合党团": (
        "宗教、民族、侨民、党派团体、特别行政区的综合事务",
        [
            ("党团综合类", "涉及综合党团领域中不便归入具体小类的综合性内容"),
            ("党派团体", "关于各党派团体的概况"),
            ("民族事务", "关于少数民族事业的发展概况"),
            ("宗教", "关于宗教事务的管理和发展情况"),
            ("侨务工作", "关于侨务工作的管理和发展概况，以及侨民概况"),
            ("港澳台工作", "关于香港、澳门、台湾的政策法规、政治、经济、科技交流往来等概况"),
        ],
    ),
}


async def _seed_classification_dict(session: AsyncSession) -> None:
    """如果 classification_dict 表为空，插入初始分类数据"""
    from app.models.classification_dict import ClassificationDict

    result = await session.execute(select(ClassificationDict).limit(1))
    if result.scalar_one_or_none():
        return

    sort_idx = 0

    # 1. 插入顶部分类 + 子类型
    for cat_label, (cat_desc, sub_types) in _SUB_TYPE_DATA.items():
        sort_idx += 1
        parent = ClassificationDict(
            dict_type="tab_category",
            label=cat_label,
            description=cat_desc,
            sort_order=sort_idx,
        )
        session.add(parent)
        await session.flush()

        for sub_sort, (sub_label, sub_desc) in enumerate(sub_types, 1):
            child = ClassificationDict(
                dict_type="article_type",
                label=sub_label,
                description=sub_desc,
                parent_id=parent.id,
                sort_order=sub_sort,
            )
            session.add(child)

    await session.flush()

    # 2. 插入主题大类 + 小类
    topic_sort = 0
    for cat_label, (cat_desc, tags) in _TOPIC_DATA.items():
        topic_sort += 1
        parent = ClassificationDict(
            dict_type="topic_category",
            label=cat_label,
            description=cat_desc,
            sort_order=topic_sort,
        )
        session.add(parent)
        await session.flush()

        for tag_sort, (tag_label, tag_desc) in enumerate(tags, 1):
            child = ClassificationDict(
                dict_type="topic_tag",
                label=tag_label,
                description=tag_desc,
                parent_id=parent.id,
                sort_order=tag_sort,
            )
            session.add(child)

    await session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动预检：在任何 DB/外部 IO 之前 fail-fast（ENVIRONMENT 合法性、必填密钥、DEBUG、存储可写）
    from app.core.preflight import run_preflight

    run_preflight(settings)

    # Startup: create tables (dev mode)
    from app.core.database import engine
    from app.models.base import Base
    import app.models.role  # noqa: F401  # 必须先于 user：User.role_id FK 指向 roles
    import app.models.tenant  # noqa: F401  # 必须先于 user：User.tenant_id FK 指向 tenants
    import app.models.user  # noqa: F401
    import app.models.document  # noqa: F401
    import app.models.doc_template  # noqa: F401
    import app.models.chat  # noqa: F401
    import app.models.uploaded_doc  # noqa: F401
    import app.models.document_version  # noqa: F401
    import app.models.operation_record  # noqa: F401
    import app.models.gov_article  # noqa: F401
    import app.models.ai_provider  # noqa: F401
    import app.models.embedding_config  # noqa: F401
    import app.models.rerank_config  # noqa: F401  # 精排服务商配置（阶段 1 rerank）
    import app.models.correction_provider  # noqa: F401
    import app.models.search_log  # noqa: F401
    import app.models.hot_search_term  # noqa: F401
    import app.models.system_config  # noqa: F401
    import app.models.read_history  # noqa: F401
    import app.models.prompt_template  # noqa: F401
    import app.models.classification_dict  # noqa: F401
    import app.models.format_template  # noqa: F401
    import app.models.document_collaborator  # noqa: F401
    import app.models.review_request  # noqa: F401  # 必须先于 document_comment：comment.review_request_id FK 指向 review_requests
    import app.models.document_comment  # noqa: F401
    import app.models.sso_session  # noqa: F401
    import app.models.import_task  # noqa: F401
    import app.models.kb_chunk  # noqa: F401  # 混合检索关键词路分块表（FK 依赖 gov_article）
    import app.models.kb_wordlist  # noqa: F401  # 检索词典（停用词/同义词/自定义词，检索词管理页维护）
    import app.models.department  # noqa: F401  # 部门 + 用户部门关联（FK 依赖 tenants/users）
    if module_enabled("iam"):
        import app.models.iam_department  # noqa: F401  # IAM 部门影子表（随 iam 模块裁除）
    import app.models.collab_yjs_update  # noqa: F401  # Yjs 增量日志（协同 realtime 回放）
    import app.models.document_block_permission  # noqa: F401  # 段落级写权限（owner 手动授权）
    import app.models.api_caller  # noqa: F401  # 开放 API 调用方（FK 依赖 tenants/users）
    import app.models.trial_usage  # noqa: F401  # 体验版用量计数（TRIAL_MODE 演示部署）
    import app.models.api_call_log  # noqa: F401  # 必须在 api_caller 之后：FK 指向 api_callers

    async with engine.begin() as conn:
        # 多 worker 并发启动时串行化建表/迁移：Postgres 建表会顺带建同名复合类型，
        # 若多个 worker 同时 create_all 会撞 pg_type_typname_nsp_index（"duplicate key … (users,2200)"）
        # 导致部分 worker 启动失败被拉起。事务级 advisory 锁，提交即自动释放，无需手动 unlock。
        await conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": 202606261})
        # Dev-mode migration: drop tables that need new columns so they get recreated.
        # This only runs if the "documents" table is missing the "user_id" column.
        needs_recreate = False
        try:
            result = await conn.run_sync(
                lambda sync_conn: sync_conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name='documents' AND column_name='user_id'"
                    )
                )
            )
            if not result.fetchone():
                needs_recreate = True
        except Exception:
            needs_recreate = True

        if needs_recreate:
            await conn.run_sync(
                lambda sync_conn: Base.metadata.drop_all(
                    bind=sync_conn,
                    tables=[
                        app.models.chat.ChatMessage.__table__,
                        app.models.chat.ChatSession.__table__,
                        app.models.document_version.DocumentVersion.__table__,
                        app.models.document.Document.__table__,
                        app.models.operation_record.OperationRecord.__table__,
                        app.models.user.User.__table__,
                    ],
                )
            )

        # Drop stale columns from gov_article that no longer exist in the model.
        # This ensures the physical table schema matches the SQLAlchemy model exactly.
        needs_gov_article_rebuild = False
        try:
            for stale_col in ("is_valid", "content_outline"):
                sql = text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name='gov_article' AND column_name= :col"
                )
                result = await conn.run_sync(
                    lambda sync_conn: sync_conn.execute(sql, {"col": stale_col})
                )
                if result.fetchone():
                    needs_gov_article_rebuild = True
                    break
        except Exception:
            needs_gov_article_rebuild = True

        if needs_gov_article_rebuild:
            await conn.run_sync(
                lambda sync_conn: Base.metadata.drop_all(
                    bind=sync_conn,
                    tables=[app.models.gov_article.GovArticle.__table__],
                )
            )

        # Add generation params to ai_providers. create_all won't add columns to
        # an existing table, so ALTER them in explicitly. Idempotent.
        # 注意：本块仅在 ai_providers 已存在（旧库缺列）时执行；全新库或表刚被
        # drop 重建时表还不存在，必须跳过 ALTER，否则会抛 UndefinedTableError。
        # 这些列已定义在模型 app.models.ai_provider 上，下面的 create_all 会
        # 一次性建出完整表，无需 ALTER。
        _ai_providers_exists = await conn.run_sync(
            lambda sync_conn: sync_conn.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_name='ai_providers' LIMIT 1"
                )
            )
        )
        if _ai_providers_exists.fetchone():
            _ai_provider_new_cols = (
                ("temperature", "FLOAT", "0.1"),
                ("top_p", "FLOAT", "0.3"),
                ("num_ctx", "INTEGER", "32768"),
                ("num_predict", "INTEGER", "4096"),
            )
            for _col, _sqltype, _default in _ai_provider_new_cols:
                _chk = await conn.run_sync(
                    lambda sync_conn, c=_col: sync_conn.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_name='ai_providers' AND column_name=:c"
                        ),
                        {"c": c},
                    )
                )
                if not _chk.fetchone():
                    await conn.execute(
                        text(
                            f"ALTER TABLE ai_providers ADD COLUMN {_col} {_sqltype} DEFAULT {_default}"
                        )
                    )

            # scene_overrides JSONB (nullable, no default) — per-scene param overrides
            _so_chk = await conn.run_sync(
                lambda sync_conn: sync_conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name='ai_providers' AND column_name='scene_overrides'"
                    )
                )
            )
            if not _so_chk.fetchone():
                await conn.execute(text("ALTER TABLE ai_providers ADD COLUMN scene_overrides JSONB"))

        await conn.run_sync(Base.metadata.create_all)

        # Existing deployments need explicit ALTER statements because create_all
        # deliberately does not modify existing tables.
        await conn.execute(text(
            "ALTER TABLE document_versions ADD COLUMN IF NOT EXISTS version_type VARCHAR(16) NOT NULL DEFAULT 'work'"
        ))
        await conn.execute(text(
            "ALTER TABLE api_callers ADD COLUMN IF NOT EXISTS callback_url VARCHAR(500)"
        ))
        # v1.4 保存回传改直推文件，「回传附文件」开关列废弃，启动时顺手清理
        # （模型已不含该列，新装环境本就不会创建，此处为空操作）
        await conn.execute(text(
            "ALTER TABLE api_callers DROP COLUMN IF EXISTS callback_include_docx"
        ))
        await conn.execute(text(
            "ALTER TABLE api_callers ADD COLUMN IF NOT EXISTS callback_headers JSONB"
        ))
        # 鉴权失败（401，无凭据/坏凭据）也落 api_call_logs 排障：未通过鉴权的请求
        # 没有调用方可归属，两列放开可空（存量部署 create_all 不会改列约束）
        await conn.execute(text(
            "ALTER TABLE api_call_logs ALTER COLUMN caller_id DROP NOT NULL"
        ))
        await conn.execute(text(
            "ALTER TABLE api_call_logs ALTER COLUMN tenant_id DROP NOT NULL"
        ))
        # v1.4 图片存储接口下线（插图一律 base64 内联），启动时顺手清理
        # （模型已不含该列，新装环境本就不会创建，此处为空操作）
        await conn.execute(text(
            "ALTER TABLE api_callers DROP COLUMN IF EXISTS image_upload_url"
        ))
        await conn.execute(text(
            "ALTER TABLE api_callers ADD COLUMN IF NOT EXISTS public_base VARCHAR(500)"
        ))
        await conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS discoverable BOOLEAN NOT NULL DEFAULT true"))
        # ── 文档来源标记 + 文档中台对接字段（幂等键 external_id、同步基线哈希/版本号）──
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS source VARCHAR(20) NOT NULL DEFAULT 'manual'"
        ))
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS external_id VARCHAR(100)"
        ))
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS external_path VARCHAR(500)"
        ))
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS sync_baseline_sha256 VARCHAR(64)"
        ))
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS sync_external_version INTEGER"
        ))
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS sync_at TIMESTAMPTZ"
        ))
        # 幂等键唯一性：tenant 内 external_id 唯一（本地文档为 NULL 不参与）
        await conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_documents_external_id "
            "ON documents (tenant_id, external_id) WHERE external_id IS NOT NULL"
        ))
        # 存量回填：开放接口导入（metadata 带来源）→ docassist；带导入特征（原文件/导入元数据）→ local
        await conn.execute(text(
            "UPDATE documents SET source = 'docassist' "
            "WHERE source = 'manual' AND metadata->'openapi_source' IS NOT NULL"
        ))
        await conn.execute(text(
            "UPDATE documents SET source = 'local' "
            "WHERE source = 'manual' AND (file_key IS NOT NULL "
            "OR metadata->'format_rules' IS NOT NULL OR metadata->'page_layout' IS NOT NULL "
            "OR metadata->'doc_title' IS NOT NULL)"
        ))
        await conn.execute(text(
            "ALTER TABLE document_versions ADD COLUMN IF NOT EXISTS external_version INTEGER"
        ))
        # 文档中台定稿回传重试队列（失败任务缓存原字节，按 1m/5m/30m 退避惰性重试）
        await conn.execute(text(
            "CREATE TABLE IF NOT EXISTS docassist_saveback_jobs ("
            "id UUID PRIMARY KEY, "
            "tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT, "
            "document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE, "
            "external_id VARCHAR(100) NOT NULL, "
            "base_sha256 VARCHAR(64), "
            "content_sha256 VARCHAR(64) NOT NULL, "
            "file_base64 TEXT NOT NULL, "
            "file_name VARCHAR(500), "
            "editor_name VARCHAR(100), "
            "attempts INTEGER NOT NULL DEFAULT 0, "
            "next_retry_at TIMESTAMPTZ, "
            "last_error TEXT, "
            "created_at TIMESTAMPTZ NOT NULL DEFAULT now(), "
            "updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
            ")"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_docassist_saveback_jobs_document_id "
            "ON docassist_saveback_jobs (document_id)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_docassist_saveback_jobs_external_id "
            "ON docassist_saveback_jobs (external_id)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_docassist_saveback_jobs_content_sha256 "
            "ON docassist_saveback_jobs (content_sha256)"
        ))
        await conn.execute(text(
            "ALTER TABLE docassist_saveback_jobs ADD COLUMN IF NOT EXISTS content_snapshot_sha VARCHAR(64)"
        ))
        await conn.execute(text(
            "ALTER TABLE document_versions ADD COLUMN IF NOT EXISTS parent_version_id UUID REFERENCES document_versions(id) ON DELETE SET NULL"
        ))
        await conn.execute(text(
            "ALTER TABLE document_comments ADD COLUMN IF NOT EXISTS review_request_id UUID REFERENCES review_requests(id) ON DELETE SET NULL"
        ))
        await conn.execute(text(
            "ALTER TABLE document_collaborators "
            "ADD COLUMN IF NOT EXISTS access_updated_at TIMESTAMPTZ NOT NULL DEFAULT now()"
        ))
        # collab_yjs_updates 由 create_all 建表；document_id 查询列补独立索引
        # （mapped_column(index=True) 只在 create_all 建表时生效）
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_collab_yjs_updates_document_id ON collab_yjs_updates (document_id)"
        ))
        # documents.content_json：Excel 协同存 Univer 快照（word 用 content_html）
        await conn.execute(text(
            "ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_json JSONB"
        ))
        # ── RAGFlow 分块能力移植：分块策略字段（auto=自动探测，存量数据默认 auto）──
        await conn.execute(text(
            "ALTER TABLE gov_article ADD COLUMN IF NOT EXISTS chunk_strategy VARCHAR(20) DEFAULT 'auto'"
        ))
        # ── 批量导入任务进度：批次字段持久化（多 worker 进度查询走数据库）──
        await conn.execute(text(
            "ALTER TABLE import_task ADD COLUMN IF NOT EXISTS batch INTEGER NOT NULL DEFAULT 0"
        ))
        await conn.execute(text(
            "ALTER TABLE import_task ADD COLUMN IF NOT EXISTS total_batches INTEGER NOT NULL DEFAULT 0"
        ))
        # ── 混合检索关键词路：kb_chunk.tokens 倒排索引 ──────────────────
        # tokens 为应用层 jieba 预分词、空格拼接的文本，PG simple 配置按空白切词
        # 即可正确识别词边界，to_tsvector + GIN 实现词条倒排命中；不依赖
        # zhparser 等中文扩展（Windows 部署环境装扩展成本高）。
        # 表本身由上方 create_all 按模型建出，这里只补 GIN 索引（幂等）。
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_kb_chunk_tokens_gin "
            "ON kb_chunk USING GIN (to_tsvector('simple', tokens))"
        ))

        # ── RBAC：系统角色 seed + users.role_id 回填（幂等） ─────────────
        import json as _rbac_json

        from app.core.permissions import (
            SUPER_ADMIN_CODE,
            USER_ROLE_CODE,
            TENANT_ADMIN_CODE,
            TENANT_ADMIN_PERMISSIONS,
            enabled_permission_codes,
        )

        # 本次部署可配置的权限点 = core + 已启用模块（裁剪档位下系统角色同步收敛）
        _enabled_perms = enabled_permission_codes()

        # 防御：Role 必须已注册到 metadata，否则 create_all 会静默漏建 roles 表
        assert "roles" in Base.metadata.tables, (
            "app.models.role 未导入，Role 未注册到 Base.metadata"
        )

        # 1) 幂等插入系统角色（ON CONFLICT DO NOTHING，绝不覆盖 permissions）
        await conn.execute(
            text(
                "INSERT INTO roles (id, name, code, description, permissions, is_system, created_at, updated_at) "
                "VALUES "
                "(gen_random_uuid(), '超级管理员', :super_code, '拥有全部权限', cast(:all_perms AS jsonb), true, now(), now()), "
                "(gen_random_uuid(), '普通用户', :user_code, '基础用户，无管理权限', '[]'::jsonb, true, now(), now()), "
                "(gen_random_uuid(), '租户管理员', :tenant_admin_code, '租户内用户管理员，仅可管理本租户普通用户', cast(:tenant_admin_perms AS jsonb), true, now(), now()) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {
                "super_code": SUPER_ADMIN_CODE,
                "user_code": USER_ROLE_CODE,
                "tenant_admin_code": TENANT_ADMIN_CODE,
                "all_perms": _rbac_json.dumps(_enabled_perms),
                "tenant_admin_perms": _rbac_json.dumps(TENANT_ADMIN_PERMISSIONS),
            },
        )

        # 系统角色权限对齐（每次启动）：
        # - super_admin 始终含当前部署全部可配置权限点（随启用模块收敛），系统角色保护禁止其被减权
        # - user 默认含全部使用类，仅当前为空时填，不覆盖管理员已做的调整
        from app.core.permissions import USE_PERMISSIONS

        await conn.execute(
            text("UPDATE roles SET permissions = cast(:all AS jsonb) WHERE code = :c"),
            {"all": _rbac_json.dumps(_enabled_perms), "c": SUPER_ADMIN_CODE},
        )
        await conn.execute(
            text(
                "UPDATE roles SET permissions = cast(:use AS jsonb) "
                "WHERE code = :c AND permissions = '[]'::jsonb"
            ),
            {"use": _rbac_json.dumps([p for p in USE_PERMISSIONS if p in set(_enabled_perms)]), "c": USER_ROLE_CODE},
        )
        # 租户管理员为固定系统角色，每次启动强制对齐权限（防止被改权后越权）
        await conn.execute(
            text("UPDATE roles SET permissions = cast(:ta AS jsonb) WHERE code = :c"),
            {"ta": _rbac_json.dumps(TENANT_ADMIN_PERMISSIONS), "c": TENANT_ADMIN_CODE},
        )

        # 体验版角色（仅 TRIAL_MODE 演示部署）：使用类权限 + 配额限制，每次启动对齐
        if settings.TRIAL_MODE:
            await conn.execute(
                text(
                    "INSERT INTO roles (id, name, code, description, permissions, is_system, created_at, updated_at) "
                    "VALUES (gen_random_uuid(), '体验用户', :trial_code, '在线体验账号：使用类功能，配额限制', "
                    "cast(:trial_perms AS jsonb), true, now(), now()) "
                    "ON CONFLICT (code) DO NOTHING"
                ),
                {
                    "trial_code": "trial",
                    "trial_perms": _rbac_json.dumps([p for p in USE_PERMISSIONS if p in set(_enabled_perms)]),
                },
            )
            await conn.execute(
                text("UPDATE roles SET permissions = cast(:t AS jsonb) WHERE code = :c"),
                {"t": _rbac_json.dumps([p for p in USE_PERMISSIONS if p in set(_enabled_perms)]), "c": "trial"},
            )

        # IAM 认证中心角色：AUTH_CENTER_BASE 配置时按 IAM_ROLES 全量 seed，
        # roleKey ↔ code 直接对齐（细粒度 7 个功能域角色 + 2 个便捷全量角色，
        # 定义见 app/core/permissions.py；多角色分配取权限并集，见 app/api/v1/iam.py）
        if settings.AUTH_CENTER_BASE:
            from app.core.permissions import IAM_ROLES

            _enabled_perm_set = set(_enabled_perms)
            for _iam_code, _spec in IAM_ROLES.items():
                _iam_perms = [p for p in _spec["perms"] if p in _enabled_perm_set]
                await conn.execute(
                    text(
                        "INSERT INTO roles (id, name, code, description, permissions, is_system, created_at, updated_at) "
                        "VALUES (gen_random_uuid(), :n, :c, :d, cast(:p AS jsonb), true, now(), now()) "
                        "ON CONFLICT (code) DO NOTHING"
                    ),
                    {"n": _spec["name"], "c": _iam_code, "d": _spec["description"], "p": _rbac_json.dumps(_iam_perms)},
                )
                # 名称/描述每次对齐（角色定义演进时文案不残留旧值）
                await conn.execute(
                    text("UPDATE roles SET name = :n, description = :d WHERE code = :c"),
                    {"n": _spec["name"], "d": _spec["description"], "c": _iam_code},
                )
                # 对齐策略：docassist_admin 每次强制对齐（随启用模块收敛）；
                # 其余角色尊重本地管理员的调整，仅权限为空时填充
                if _iam_code == "docassist_admin":
                    await conn.execute(
                        text("UPDATE roles SET permissions = cast(:p AS jsonb) WHERE code = :c"),
                        {"p": _rbac_json.dumps(_iam_perms), "c": _iam_code},
                    )
                else:
                    await conn.execute(
                        text(
                            "UPDATE roles SET permissions = cast(:p AS jsonb) "
                            "WHERE code = :c AND permissions = '[]'::jsonb"
                        ),
                        {"p": _rbac_json.dumps(_iam_perms), "c": _iam_code},
                    )

        # 2) users 加 role_id 列（幂等）
        _role_id_col = await conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='users' AND column_name='role_id'"
            )
        )
        if not _role_id_col.fetchone():
            await conn.execute(text("ALTER TABLE users ADD COLUMN role_id UUID"))
            await conn.execute(
                text("CREATE INDEX IF NOT EXISTS ix_users_role_id ON users (role_id)")
            )

        # 3) 取系统角色 id（无论本次还是历史插入）
        _super_admin_id = (
            await conn.execute(
                text("SELECT id FROM roles WHERE code = :c"), {"c": SUPER_ADMIN_CODE}
            )
        ).scalar_one()
        _user_role_id = (
            await conn.execute(
                text("SELECT id FROM roles WHERE code = :c"), {"c": USER_ROLE_CODE}
            )
        ).scalar_one()

        # 4) 回填 role_id（仅 role_id IS NULL，幂等；不覆盖管理员已做的角色分配）
        await conn.execute(
            text(
                "UPDATE users SET role_id = :sid "
                "WHERE role_id IS NULL AND role = 'admin'"
            ),
            {"sid": _super_admin_id},
        )
        await conn.execute(
            text(
                "UPDATE users SET role_id = :uid "
                "WHERE role_id IS NULL AND role = 'user'"
            ),
            {"uid": _user_role_id},
        )
        # 兜底：历史脏值（role 非 admin/user 或 NULL）→ 普通角色
        await conn.execute(
            text("UPDATE users SET role_id = :uid WHERE role_id IS NULL"),
            {"uid": _user_role_id},
        )

        # 5) role_id FK 约束 ON DELETE RESTRICT（幂等）
        _role_fk = await conn.execute(
            text(
                "SELECT 1 FROM information_schema.table_constraints "
                "WHERE table_name='users' AND constraint_name='users_role_id_fkey'"
            )
        )
        if not _role_fk.fetchone():
            await conn.execute(
                text(
                    "ALTER TABLE users ADD CONSTRAINT users_role_id_fkey "
                    "FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE RESTRICT"
                )
            )

        # 6) code 唯一索引兜底
        await conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS ux_roles_code ON roles (code)")
        )

        # 7) 自检：仍存在 role_id IS NULL 的用户则告警并补齐（防构造点漏写）
        _null_cnt = (
            await conn.execute(
                text("SELECT count(*) FROM users WHERE role_id IS NULL")
            )
        ).scalar()
        if _null_cnt:
            print(f"[migrate] WARN: {_null_cnt} users with NULL role_id, backfilling")
            await conn.execute(
                text("UPDATE users SET role_id = :uid WHERE role_id IS NULL"),
                {"uid": _user_role_id},
            )

        # ── 多租户：tenants 表 + 默认租户 seed + users/业务表 tenant_id 回填（幂等） ─────────
        # 防御：tenant 模型必须已注册到 metadata，否则 create_all 漏建 tenants 表
        assert "tenants" in Base.metadata.tables, (
            "app.models.tenant 未导入，Tenant 未注册到 Base.metadata"
        )

        _ENV_CODE_MAP = {"production": "kjb", "production2": "xtjs"}
        _env_code = _ENV_CODE_MAP.get(os.getenv("ENVIRONMENT", "development"), "default")

        # 1) 幂等 seed 默认租户目录（kjb/xtjs/default）
        await conn.execute(
            text(
                "INSERT INTO tenants (id, name, code, is_default, is_active, created_at, updated_at) VALUES "
                "(gen_random_uuid(), '科技部（一体化）', 'kjb', false, true, now(), now()), "
                "(gen_random_uuid(), '协同办公', 'xtjs', false, true, now(), now()), "
                "(gen_random_uuid(), '默认租户', 'default', false, true, now(), now()) "
                "ON CONFLICT (code) DO NOTHING"
            )
        )
        # 2) 按本部署 ENVIRONMENT 校正默认租户（全表恰 1 条，每次启动重定）
        await conn.execute(text("UPDATE tenants SET is_default = false"))
        await conn.execute(
            text("UPDATE tenants SET is_default = true WHERE code = :c"),
            {"c": _env_code},
        )

        # 3) users.tenant_id：加列 → 索引 → 回填默认租户 → FK → NOT NULL
        _u_tcol = await conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='users' AND column_name='tenant_id'"
            )
        )
        if not _u_tcol.fetchone():
            await conn.execute(text("ALTER TABLE users ADD COLUMN tenant_id UUID"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_tenant_id ON users (tenant_id)"))
        await conn.execute(
            text(
                "UPDATE users SET tenant_id = (SELECT id FROM tenants WHERE is_default = true) "
                "WHERE tenant_id IS NULL"
            )
        )
        _u_fk = await conn.execute(
            text(
                "SELECT 1 FROM information_schema.table_constraints "
                "WHERE table_name='users' AND constraint_name='users_tenant_id_fkey'"
            )
        )
        if not _u_fk.fetchone():
            await conn.execute(
                text(
                    "ALTER TABLE users ADD CONSTRAINT users_tenant_id_fkey "
                    "FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE RESTRICT"
                )
            )
        await conn.execute(text("ALTER TABLE users ALTER COLUMN tenant_id SET NOT NULL"))

        # 4) Tier1 业务表 tenant_id：每表「加列 → 索引 → 回填 → 默认兜底 → FK → NOT NULL」
        #    UUID user_id 的表按 user.tenant_id 回填；document_versions 按 document；
        #    read_history/search_log 的 user_id 是 String(hex)，回填默认租户（日志低风险）
        _tier1 = [
            ("documents", "documents_tenant_id_fkey",
             "UPDATE documents SET tenant_id = u.tenant_id FROM users u WHERE u.id = documents.user_id"),
            ("document_versions", "document_versions_tenant_id_fkey",
             "UPDATE document_versions SET tenant_id = d.tenant_id FROM documents d WHERE d.id = document_versions.document_id"),
            ("chat_sessions", "chat_sessions_tenant_id_fkey",
             "UPDATE chat_sessions SET tenant_id = u.tenant_id FROM users u WHERE u.id = chat_sessions.user_id"),
            ("operation_records", "operation_records_tenant_id_fkey",
             "UPDATE operation_records SET tenant_id = u.tenant_id FROM users u WHERE u.id = operation_records.user_id"),
            ("sso_sessions", "sso_sessions_tenant_id_fkey",
             "UPDATE sso_sessions SET tenant_id = u.tenant_id FROM users u WHERE u.id = sso_sessions.user_id"),
            ("user_favorites", "user_favorites_tenant_id_fkey",
             "UPDATE user_favorites SET tenant_id = u.tenant_id FROM users u WHERE u.id = user_favorites.user_id"),
            ("read_history", "read_history_tenant_id_fkey", None),
            ("search_log", "search_log_tenant_id_fkey", None),
        ]
        _default_tenant_subq = "(SELECT id FROM tenants WHERE is_default = true)"
        for _tbl, _fk, _backfill in _tier1:
            _tc = await conn.execute(
                text(
                    f"SELECT column_name FROM information_schema.columns "
                    f"WHERE table_name='{_tbl}' AND column_name='tenant_id'"
                )
            )
            if not _tc.fetchone():
                await conn.execute(text(f"ALTER TABLE {_tbl} ADD COLUMN tenant_id UUID"))
                await conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{_tbl}_tenant_id ON {_tbl} (tenant_id)"))
            if _backfill:
                await conn.execute(text(_backfill))
            # 默认租户兜底（覆盖回填未命中的孤儿行 + String-user_id 表）
            await conn.execute(
                text(f"UPDATE {_tbl} SET tenant_id = {_default_tenant_subq} WHERE tenant_id IS NULL")
            )
            _tfk = await conn.execute(
                text(
                    f"SELECT 1 FROM information_schema.table_constraints "
                    f"WHERE table_name='{_tbl}' AND constraint_name='{_fk}'"
                )
            )
            if not _tfk.fetchone():
                await conn.execute(
                    text(
                        f"ALTER TABLE {_tbl} ADD CONSTRAINT {_fk} "
                        f"FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE RESTRICT"
                    )
                )
            await conn.execute(text(f"ALTER TABLE {_tbl} ALTER COLUMN tenant_id SET NOT NULL"))

        # 5) uploaded_docs 补 user_id（既有 bug）+ tenant_id（回填默认租户）
        _ud_ucol = await conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='uploaded_docs' AND column_name='user_id'"
            )
        )
        if not _ud_ucol.fetchone():
            await conn.execute(text("ALTER TABLE uploaded_docs ADD COLUMN user_id UUID"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_uploaded_docs_user_id ON uploaded_docs (user_id)"))
        _ud_tcol = await conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='uploaded_docs' AND column_name='tenant_id'"
            )
        )
        if not _ud_tcol.fetchone():
            await conn.execute(text("ALTER TABLE uploaded_docs ADD COLUMN tenant_id UUID"))
            await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_uploaded_docs_tenant_id ON uploaded_docs (tenant_id)"))
        await conn.execute(
            text(f"UPDATE uploaded_docs SET tenant_id = {_default_tenant_subq} WHERE tenant_id IS NULL")
        )
        _ud_fk = await conn.execute(
            text(
                "SELECT 1 FROM information_schema.table_constraints "
                "WHERE table_name='uploaded_docs' AND constraint_name='uploaded_docs_tenant_id_fkey'"
            )
        )
        if not _ud_fk.fetchone():
            await conn.execute(
                text(
                    "ALTER TABLE uploaded_docs ADD CONSTRAINT uploaded_docs_tenant_id_fkey "
                    "FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE RESTRICT"
                )
            )
        await conn.execute(text("ALTER TABLE uploaded_docs ALTER COLUMN tenant_id SET NOT NULL"))

        # 6) provider 三表 + system_config 加 tenant_id nullable（NULL=全局目录；不加 NOT NULL）
        for _ptbl in ("ai_providers", "embedding_providers", "correction_providers", "system_config"):
            _pc = await conn.execute(
                text(
                    f"SELECT column_name FROM information_schema.columns "
                    f"WHERE table_name='{_ptbl}' AND column_name='tenant_id'"
                )
            )
            if not _pc.fetchone():
                await conn.execute(text(f"ALTER TABLE {_ptbl} ADD COLUMN tenant_id UUID"))
                await conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{_ptbl}_tenant_id ON {_ptbl} (tenant_id)"))
            _pfk = await conn.execute(
                text(
                    f"SELECT 1 FROM information_schema.table_constraints "
                    f"WHERE table_name='{_ptbl}' AND constraint_name='{_ptbl}_tenant_id_fkey'"
                )
            )
            if not _pfk.fetchone():
                await conn.execute(
                    text(
                        f"ALTER TABLE {_ptbl} ADD CONSTRAINT {_ptbl}_tenant_id_fkey "
                        f"FOREIGN KEY (tenant_id) REFERENCES tenants(id) ON DELETE RESTRICT"
                    )
                )

        # 7) 自检：tenant_id 仍 NULL 的行告警（NOT NULL 已设，此处防御性打印）
        for _tbl in ("users", "documents", "document_versions", "chat_sessions", "operation_records", "sso_sessions", "read_history", "search_log", "user_favorites", "uploaded_docs"):
            _n = (await conn.execute(text(f"SELECT count(*) FROM {_tbl} WHERE tenant_id IS NULL"))).scalar()
            if _n:
                print(f"[migrate] WARN: {_tbl} has {_n} rows with NULL tenant_id")

        # Migrate: add timeout columns to ai_providers if missing
        _col_defaults: dict[str, str] = {
            "timeout_chat": "INTEGER NOT NULL DEFAULT 120",
            "timeout_stream": "INTEGER NOT NULL DEFAULT 180",
            "timeout_metadata": "INTEGER NOT NULL DEFAULT 300",
        }
        for col_name, col_type in _col_defaults.items():
            check = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='ai_providers' AND column_name = :col"
            )
            exists = await conn.run_sync(
                lambda sync_conn, c=col_name: sync_conn.execute(check, {"col": c})
            )
            if not exists.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE ai_providers ADD COLUMN {col_name} {col_type}"
                ))

        # Migrate: add file upload columns to gov_article if missing (文件上传转 MD 功能)
        _gov_file_cols: dict[str, str] = {
            "file_url": "VARCHAR(500)",
            "file_type": "VARCHAR(16)",
            "markdown_content": "TEXT",
        }
        for col_name, col_type in _gov_file_cols.items():
            check = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='gov_article' AND column_name = :col"
            )
            exists = await conn.run_sync(
                lambda sync_conn, c=col_name: sync_conn.execute(check, {"col": c})
            )
            if not exists.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE gov_article ADD COLUMN {col_name} {col_type}"
                ))

        # Migrate: add meta_status / meta_error columns to gov_article if missing
        _gov_cols: dict[str, str] = {
            "meta_status": "INTEGER NOT NULL DEFAULT 0",
            "meta_error": "VARCHAR(1024)",
        }
        for col_name, col_type in _gov_cols.items():
            check = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='gov_article' AND column_name = :col"
            )
            exists = await conn.run_sync(
                lambda sync_conn, c=col_name: sync_conn.execute(check, {"col": c})
            )
            if not exists.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE gov_article ADD COLUMN {col_name} {col_type}"
                ))

        # Migrate: 部门权限体系阶段2 — gov_article 可见范围 4 列（幂等）
        # 存量行由 DEFAULT 'cross_tenant' 自动覆盖，三个关联字段保持 NULL（历史行为：所有人可见）
        # 注意：tenant_id/user_id/visibility_dept_id 保持 nullable 且不回填，与 cross_tenant 语义一致
        _gov_vis_cols: dict[str, str] = {
            "visibility": "VARCHAR(20) NOT NULL DEFAULT 'cross_tenant'",
            "visibility_dept_id": "UUID",
            "tenant_id": "UUID",
            "user_id": "UUID",
        }
        for col_name, col_type in _gov_vis_cols.items():
            check = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='gov_article' AND column_name = :col"
            )
            exists = await conn.run_sync(
                lambda sync_conn, c=col_name: sync_conn.execute(check, {"col": c})
            )
            if not exists.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE gov_article ADD COLUMN {col_name} {col_type}"
                ))
        # 索引 + 外键（幂等）：visibility/tenant_id 复合索引、visibility_dept_id、user_id 单列索引
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_gov_article_visibility_tenant ON gov_article (visibility, tenant_id)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_gov_article_visibility_dept_id ON gov_article (visibility_dept_id)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_gov_article_user_id ON gov_article (user_id)"
        ))
        _gov_fk_defs = [
            ("gov_article_visibility_dept_id_fkey", "visibility_dept_id", "departments", "RESTRICT"),
            ("gov_article_tenant_id_fkey", "tenant_id", "tenants", "RESTRICT"),
            ("gov_article_user_id_fkey", "user_id", "users", "SET NULL"),
        ]
        for _fk_name, _fk_col, _fk_ref, _fk_del in _gov_fk_defs:
            _gfk = await conn.execute(
                text(
                    "SELECT 1 FROM information_schema.table_constraints "
                    f"WHERE table_name='gov_article' AND constraint_name='{_fk_name}'"
                )
            )
            if not _gfk.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE gov_article ADD CONSTRAINT {_fk_name} "
                    f"FOREIGN KEY ({_fk_col}) REFERENCES {_fk_ref}(id) ON DELETE {_fk_del}"
                ))

        # Migrate: add created_at / updated_at columns to chat_messages if missing
        _chat_msg_cols: dict[str, str] = {
            "created_at": "TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()",
            "updated_at": "TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now()",
        }
        for col_name, col_type in _chat_msg_cols.items():
            check = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='chat_messages' AND column_name = :col"
            )
            exists = await conn.run_sync(
                lambda sync_conn, c=col_name: sync_conn.execute(check, {"col": c})
            )
            if not exists.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE chat_messages ADD COLUMN {col_name} {col_type}"
                ))

        # Migrate: drop NOT NULL constraint on gov_article classification columns (for batch import)
        _nullable_cols = ["tab_category", "article_type", "topic_tags"]
        for _nc in _nullable_cols:
            _null_check = text(
                "SELECT is_nullable FROM information_schema.columns "
                "WHERE table_name='gov_article' AND column_name = :col"
            )
            _row = await conn.run_sync(
                lambda sync_conn, c=_nc: sync_conn.execute(_null_check, {"col": c})
            )
            _r = _row.fetchone()
            if _r and _r[0] == "NO":
                await conn.execute(text(
                    f"ALTER TABLE gov_article ALTER COLUMN {_nc} DROP NOT NULL"
                ))
                print(f"[migrate] gov_article.{_nc}: dropped NOT NULL constraint")

        # Create user_favorites table if not exists
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS user_favorites (
                user_id UUID NOT NULL REFERENCES users(id),
                article_id VARCHAR(64) NOT NULL REFERENCES gov_article(id) ON DELETE CASCADE,
                created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                PRIMARY KEY (user_id, article_id)
            )
        """))

        # 协同编辑 — 创建文档协同者关联表
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS document_collaborators (
                document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                permission VARCHAR(20) NOT NULL DEFAULT 'edit',
                added_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(),
                added_by UUID NOT NULL REFERENCES users(id),
                PRIMARY KEY (document_id, user_id)
            )
        """))

        # Migrate: user_favorites 外键加 ON DELETE CASCADE（文章物理删除时自动清理收藏）
        _fk_check = await conn.execute(text(
            "SELECT 1 FROM information_schema.table_constraints tc "
            "JOIN pg_catalog.pg_constraint pg ON pg.conname = tc.constraint_name "
            "WHERE tc.table_name = 'user_favorites' "
            "AND tc.constraint_name = 'user_favorites_article_id_fkey' "
            "AND tc.constraint_type = 'FOREIGN KEY' "
            "AND pg.confdeltype != 'c'"
        ))
        if _fk_check.first():
            await conn.execute(text(
                "ALTER TABLE user_favorites "
                "DROP CONSTRAINT user_favorites_article_id_fkey, "
                "ADD CONSTRAINT user_favorites_article_id_fkey "
                "FOREIGN KEY (article_id) REFERENCES gov_article(id) ON DELETE CASCADE"
            ))

        # Migrate: add category + created_by columns to format_templates if missing
        _ft_cols: dict[str, str] = {
            "category": "VARCHAR(20) NOT NULL DEFAULT 'system'",
            "created_by": "UUID REFERENCES users(id)",
        }
        for col_name, col_type in _ft_cols.items():
            ft_check = text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='format_templates' AND column_name = :col"
            )
            ft_exists = await conn.run_sync(
                lambda sync_conn, c=col_name: sync_conn.execute(ft_check, {"col": c})
            )
            if not ft_exists.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE format_templates ADD COLUMN {col_name} {col_type}"
                ))

        # Migrate: make format_templates.code nullable (for user templates without code)
        _ft_code_check = text(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_name='format_templates' AND column_name = 'code'"
        )
        _ft_code_row = await conn.run_sync(
            lambda sync_conn: sync_conn.execute(_ft_code_check)
        )
        _ft_code_result = _ft_code_row.fetchone()
        if _ft_code_result and _ft_code_result[0] == "NO":
            await conn.execute(text(
                "ALTER TABLE format_templates ALTER COLUMN code DROP NOT NULL"
            ))
            # Also drop the unique constraint if it exists
            await conn.execute(text(
                "ALTER TABLE format_templates DROP CONSTRAINT IF EXISTS format_templates_code_key"
            ))

        # Migrate: 给 users 表补 sso_profile JSONB 列（存 SSO 用户信息全量，含组织机构）
        _sso_profile_check = text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='users' AND column_name='sso_profile'"
        )
        _sso_profile_exists = await conn.run_sync(
            lambda sync_conn: sync_conn.execute(_sso_profile_check)
        )
        if not _sso_profile_exists.fetchone():
            await conn.execute(text("ALTER TABLE users ADD COLUMN sso_profile JSONB"))

        # Migrate: 给 users 表补 sso_subject 列（SSO 稳定用户标识，连接键）
        _sso_subject_check = text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='users' AND column_name='sso_subject'"
        )
        _sso_subject_exists = await conn.run_sync(
            lambda sync_conn: sync_conn.execute(_sso_subject_check)
        )
        if not _sso_subject_exists.fetchone():
            await conn.execute(text("ALTER TABLE users ADD COLUMN sso_subject VARCHAR(128)"))
            await conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_sso_subject ON users (sso_subject)"))

        # Migrate: 给 users 补 must_change_password 列（首登强制改密标记；存量 + SSO/COS 默认 false）
        _mcp_check = text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='users' AND column_name='must_change_password'"
        )
        _mcp_exists = await conn.run_sync(lambda sync_conn: sync_conn.execute(_mcp_check))
        if not _mcp_exists.fetchone():
            await conn.execute(
                text("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE")
            )

        # Migrate: convert naive TIMESTAMP columns to TIMESTAMPTZ
        _tz_migrations: list[tuple[str, str]] = [
            ("documents", "created_at"),
            ("documents", "updated_at"),
            ("users", "created_at"),
            ("users", "updated_at"),
            ("chat_sessions", "created_at"),
            ("chat_sessions", "updated_at"),
            ("chat_messages", "created_at"),
            ("chat_messages", "updated_at"),
            ("operation_records", "created_at"),
            ("operation_records", "updated_at"),
            ("gov_article", "create_time"),
            ("gov_article", "update_time"),
            ("user_favorites", "created_at"),
            ("read_history", "accessed_at"),
            ("search_log", "search_time"),
            ("hot_search_term", "created_at"),
            ("hot_search_term", "updated_at"),
        ]
        for table_name, col_name in _tz_migrations:
            tz_check = text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = :table AND column_name = :col"
            )
            row = await conn.run_sync(
                lambda sync_conn, t=table_name, c=col_name: sync_conn.execute(
                    tz_check, {"table": t, "col": c}
                )
            )
            result = row.fetchone()
            if result and result[0] == "timestamp without time zone":
                await conn.execute(text(
                    f'ALTER TABLE "{table_name}" ALTER COLUMN "{col_name}" '
                    f"TYPE TIMESTAMPTZ USING \"{col_name}\" AT TIME ZONE 'Asia/Shanghai'"
                ))

        # 为全文模糊搜索加速：启用 pg_trgm 扩展 + 创建 GIN 三元组索引
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_gov_article_full_content_trgm "
            "ON gov_article USING gin (full_content gin_trgm_ops)"
        ))
        # 标题列 ILIKE 粗筛提速（检索优化 5.1 原计划项）：列表关键词搜索的
        # title/metadata/全文三种模式都含标题 ILIKE，无索引时该列为全表扫描
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_gov_article_title_trgm "
            "ON gov_article USING gin (title gin_trgm_ops)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_documents_content_html_trgm "
            "ON documents USING gin (content_html gin_trgm_ops)"
        ))

        # 协同办公：documents 表新增 source_document_id 列
        _src_col = await conn.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name='documents' AND column_name='source_document_id'"
        ))
        if not _src_col.fetchone():
            await conn.execute(text(
                "ALTER TABLE documents ADD COLUMN source_document_id UUID "
                "REFERENCES documents(id) ON DELETE SET NULL"
            ))
            await conn.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_documents_source_document_id "
                "ON documents (source_document_id)"
            ))

    # Seed default admin user
    from sqlalchemy import select
    from app.core.database import async_session
    from app.core.security import hash_password
    from app.models.user import User

    # 回填存量 gov_documents chunks 的 tenant_id metadata（一次性，system_config 标记；Chroma 不可用则跳过下次重试）
    # 仅知识库模块启用时执行（Chroma 向量库属知识库基础设施）
    if module_enabled("knowledge"):
        try:
            async with async_session() as _bf_session:
                from app.models.system_config import SystemConfig
                from app.models.uploaded_doc import UploadedDoc

                _bf_marker = (
                    await _bf_session.execute(
                        select(SystemConfig).where(SystemConfig.key == "chroma_tenant_backfilled")
                    )
                ).scalar_one_or_none()
                if not _bf_marker:
                    _docs = (await _bf_session.execute(select(UploadedDoc.id, UploadedDoc.tenant_id))).all()
                    if _docs:
                        from app.services.chroma_service import backfill_tenant_metadata

                        _n = backfill_tenant_metadata([(str(d.id), str(d.tenant_id)) for d in _docs])
                        print(f"[migrate] backfilled tenant_id metadata for {_n} gov_documents chunks")
                    _bf_session.add(
                        SystemConfig(key="chroma_tenant_backfilled", value="true", description="Chroma tenant_id 回填完成标记")
                    )
                    await _bf_session.commit()
        except Exception as _bf_err:
            print(f"[migrate] Chroma tenant backfill skipped (will retry next startup): {_bf_err}")

    # 社区版不预置 admin（源码公开则默认密码形同虚设），统一走 scripts/create_admin.py；
    # 内部部署保留预置以便首启即用（must_change_password 强制首登改密）
    if os.getenv("ENVIRONMENT") != "community":
        # 社区版不预置 admin（源码公开则默认密码形同虚设），统一走 scripts/create_admin.py；
        # 内部部署保留预置以便首启即用（must_change_password 强制首登改密）
        async with async_session() as session:
            result = await session.execute(
                select(User).where(User.username == "admin")
            )
            if not result.scalar_one_or_none():
                from app.core.permissions import SUPER_ADMIN_CODE
                from app.models.role import Role

                sa_result = await session.execute(
                    select(Role.id).where(Role.code == SUPER_ADMIN_CODE)
                )
                super_admin_id = sa_result.scalar_one_or_none()
                # 默认租户（迁移已 seed，每启动校正恰 1 条）—— admin 归属默认租户
                from app.models.tenant import Tenant

                default_tenant_id = (
                    await session.execute(select(Tenant.id).where(Tenant.is_default.is_(True)))
                ).scalar_one()
                admin = User(
                    username="admin",
                    password_hash=hash_password("Bj2008@@##"),
                    display_name="系统管理员",
                    role="admin",
                    role_id=super_admin_id,  # 显式绑超管，避免首启 role_id=NULL 锁死
                    tenant_id=default_tenant_id,
                    must_change_password=True,  # 首启 admin 口令已半公开，首登强制改密
                )
                session.add(admin)
                await session.commit()

    # ── dev/test 演示数据：三租户绑定不同主题 + 三演示用户（production/production2/community 不执行） ──
    if os.getenv("ENVIRONMENT", "development") not in ("production", "production2", "community"):
        async with async_session() as session:
            from sqlalchemy import update

            from app.models.tenant import Tenant
            from app.core.permissions import USER_ROLE_CODE
            from app.models.role import Role

            # 1) 三租户绑定不同主题（仅 theme_id 为空时设，幂等；超管可后续改）
            for code, theme in (("default", "default"), ("kjb", "red"), ("xtjs", "dark")):
                await session.execute(
                    update(Tenant).where(Tenant.code == code, Tenant.theme_id.is_(None)).values(theme_id=theme)
                )
            # 2) 三演示用户（各属一租户，普通角色，密码 demo123456），不存在才建
            user_role_id = (
                await session.execute(select(Role.id).where(Role.code == USER_ROLE_CODE))
            ).scalar_one()
            tenant_ids = {r.code: r.id for r in (await session.execute(select(Tenant))).scalars()}
            for uname, tcode in (("demo_blue", "default"), ("demo_red", "kjb"), ("demo_dark", "xtjs")):
                if not (await session.execute(select(User).where(User.username == uname))).scalar_one_or_none():
                    session.add(
                        User(
                            username=uname,
                            password_hash=hash_password("demo123456"),
                            display_name=f"演示·{uname}",
                            role="user",
                            role_id=user_role_id,
                            tenant_id=tenant_ids[tcode],
                        )
                    )
            await session.commit()

    import asyncio

    # 知识库同步后台任务：仅知识库模块启用时启动（依赖 Chroma/embedding）
    sync_task = None
    if module_enabled("knowledge"):
        from app.services.sync_service import run_sync_loop

        sync_task = asyncio.ensure_future(run_sync_loop())

    async with async_session() as session:
        # Default AI 对话服务商：AI 底座（生成/校对/改写/问答），core 恒 seed
        from app.models.ai_provider import AIProvider
        result = await session.execute(select(AIProvider).limit(1))
        if not result.scalar_one_or_none():
            provider = AIProvider(
                name="Default Ollama",
                api_base="http://127.0.0.1:11434/v1",
                api_key="",
                default_model="qwen3.5:9b",
                is_active=True,
            )
            session.add(provider)
            await session.commit()

        # 向量服务商：知识库基础设施（语义检索/查重/索引），仅知识库模块 seed
        if module_enabled("knowledge"):
            from app.models.embedding_config import EmbeddingProvider
            result = await session.execute(select(EmbeddingProvider).limit(1))
            if not result.scalar_one_or_none():
                emb = EmbeddingProvider(
                    name="Default Ollama",
                    api_base="http://127.0.0.1:11434/v1",
                    api_key="",
                    model="bge-m3:latest",
                    is_active=True,
                )
                session.add(emb)
                await session.commit()

        # 纠错服务：AI 模块（文档校对），仅 ai 模块 seed
        if module_enabled("ai"):
            from app.models.correction_provider import CorrectionProvider
            result = await session.execute(select(CorrectionProvider).limit(1))
            if not result.scalar_one_or_none():
                correction = CorrectionProvider(
                    name="纠错服务",
                    api_base="http://corrector:8000",
                    timeout=30,
                    is_active=True,
                )
                session.add(correction)
                await session.commit()

        # 精排服务：知识库模块（检索精排），仅 knowledge 模块 seed。
        # 地址按环境取值：dev 后端跑宿主机（compose 仅绑 127.0.0.1:9997）；test/prod 后端在容器内走服务名。
        # 激活后服务未就绪不影响检索：safe_rerank 失败自动降级为原顺序。
        if module_enabled("knowledge"):
            from app.models.rerank_config import RerankProvider
            result = await session.execute(select(RerankProvider).limit(1))
            if not result.scalar_one_or_none():
                _rerank_api_base = (
                    "http://xinference:9997/v1"
                    if os.getenv("ENVIRONMENT", "development") not in ("development", "development2")
                    else "http://127.0.0.1:9997/v1"
                )
                rerank = RerankProvider(
                    name="精排服务",
                    api_base=_rerank_api_base,
                    api_key="",
                    model="bge-reranker-v2-m3",
                    timeout=10,
                    candidate_n=40,
                    top_k=5,
                    is_active=True,
                )
                session.add(rerank)
                await session.commit()

        # 提示词模板：AI 模块（生成/校对/改写用），仅 ai 模块 seed
        if module_enabled("ai"):
            from app.services.prompt_service import seed_prompt_templates
            await seed_prompt_templates()

        # 分类字典：知识库内容管理，仅知识库模块 seed
        if module_enabled("knowledge"):
            await _seed_classification_dict(session)

    # Seed format templates (排版模板)：编辑器能力
    if module_enabled("editor"):
        from app.api.v1.format_templates import seed_format_templates
        await seed_format_templates()

    # Seed 知识库运行参数配置 + ALTER TABLE 补充 description 列：知识库模块
    if module_enabled("knowledge"):
        try:
            async with async_session() as session:
                await session.execute(
                    text("ALTER TABLE system_config ADD COLUMN IF NOT EXISTS description VARCHAR(200) NOT NULL DEFAULT ''")
                )
                await session.commit()
        except Exception:
            pass
        from app.services.kb_config import seed_kb_config
        await seed_kb_config()
        # 检索词典播种：内置词表 + 遗留 txt 文件词条灌入 kb_wordlist（幂等，
        # system_config 落播种标志），此后 DB 是词表唯一权威源
        from app.services.retrieval.wordlist_cache import seed_builtin_wordlist
        await seed_builtin_wordlist()


    yield

    # Shutdown: cancel the sync loop
    if sync_task is not None:
        sync_task.cancel()
        try:
            await sync_task
        except asyncio.CancelledError:
            pass


# 体验部署不暴露 API Schema（/docs /redoc /openapi.json）：公网 strangers 可借此
# 枚举全部端点与参数形状，属于无谓的攻击面放大；内部部署保留便于联调。
_schema_kwargs = (
    {} if not settings.TRIAL_MODE else {"docs_url": None, "redoc_url": None, "openapi_url": None}
)
app = FastAPI(title=settings.APP_NAME, lifespan=lifespan, **_schema_kwargs)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

# 认证中心服务端回调接口（独立于 /api/v1 命名空间，地址按协议固定登记在认证中心 sys_client）
if module_enabled("iam"):
    from app.api.v1.iam import iam_sync_router  # noqa: E402

    app.include_router(iam_sync_router, prefix="/api/iam", tags=["iam"])

class AttachmentStaticFiles(StaticFiles):
    """上传静态服务加固：svg/html/xml 等可执行标记类强制按二进制下载返回。

    上传接口不限文件类型（知识库附件/图片本就多样），若按原类型内联服务，
    直开上传的 svg/html 即同源执行脚本，可窃取 localStorage 凭证造成存储型 XSS；
    强制 octet-stream 后浏览器只下载不执行。<img>/<embed> 引用不受影响。
    """

    _FORCE_DOWNLOAD_TYPES = {
        ".svg": "application/octet-stream",
        ".svgz": "application/octet-stream",
        ".html": "application/octet-stream",
        ".htm": "application/octet-stream",
        ".xhtml": "application/octet-stream",
        ".xml": "text/plain",
    }

    def file_response(self, full_path: os.PathLike | str, stat_result, scope, status_code: int = 200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        forced = self._FORCE_DOWNLOAD_TYPES.get(os.path.splitext(str(full_path))[1].lower())
        if forced:
            response.headers["Content-Type"] = forced
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response


# Serve uploaded images as static files
_upload_dir = os.path.abspath(settings.UPLOAD_DIR)
os.makedirs(os.path.join(_upload_dir, "images"), exist_ok=True)
app.mount("/uploads", AttachmentStaticFiles(directory=_upload_dir), name="uploads")

# 知识库图片/附件静态文件服务（正文 HTML 中附件 URL 前缀指向此目录，见挂载路径）
_kh_dir = os.path.abspath(settings.FILE_BASE_DIR)
os.makedirs(_kh_dir, exist_ok=True)
app.mount("/kht-files", AttachmentStaticFiles(directory=_kh_dir), name="kht-files")

# 知识库新建内容上传目录（FILE_BASE_DIR 下子目录，随附件目录卷映射到宿主机）
_kb_upload_dir = os.path.join(_kh_dir, settings.KB_UPLOAD_SUBDIR)
os.makedirs(_kb_upload_dir, exist_ok=True)


@app.get("/health")
async def health():
    return {"status": "ok"}
