from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
import html
import re
import sys
from urllib.parse import quote

import yaml
from markdown.extensions.toc import slugify, unique
from mindmap_topics import CURATED_TOPICS

ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT / "Java"
CONFIG_FILE = ROOT / "mkdocs.yml"
OUTPUT_FILE = DOCS_DIR / "思维导图.md"
SELF_PAGE = "思维导图.md"
OVERVIEW_PAGES = {
    "index.md",
    "Java后端学习规划.md",
    "手册/00-阅读指南.md",
    "知识图谱.md",
    "实验指南.md",
}
GROUPS = [
    ("学习总览与实验", "#3157a4", True),
    ("Java 语言与现代特性", "#16735c", False),
    ("工程化与语言进阶", "#9a5b13", False),
    ("并发、JVM 与计算机基础", "#7651a8", False),
    ("数据库与持久层", "#a23b52", False),
    ("Web 与 Spring", "#16728a", False),
    ("缓存、中间件与分布式", "#72543b", False),
    ("复习、易错点与面试", "#9b416f", True),
]
SCENARIO_COLOR = "#455a64"
EXCLUDED_HEADINGS = (
    "前置自检",
    "自测",
    "延伸阅读",
    "本章小结",
    "参考答案",
    "通关",
    "知识地图",
    "章节导航",
    "章节目录",
    "开始之前",
)
GENERIC_HEADINGS = (
    "它解决什么问题",
    "核心原理",
    "正确用法",
    "版本对照",
    "对比与选型",
    "常见坑",
    "零基础必读",
)
SCENARIOS = [
    ("一次 HTTPS 请求到数据库", [
        ("DNS、TCP/QUIC、TLS 与请求链路", "手册/专题B-SQL与计算机基础/02-计算机网络.md", "一次 HTTPS 请求"),
        ("Nginx 反向代理、负载均衡与限流", "手册/第10卷-缓存与中间件/08-Nginx.md", None),
        ("Tomcat Connector、Container 与线程模型", "手册/第9卷-Web与Spring/02-Tomcat架构与请求处理.md", None),
        ("Filter、Interceptor 与 AOP 执行顺序", "手册/第9卷-Web与Spring/09-拦截器过滤器与AOP执行顺序.md", None),
        ("DispatcherServlet 与 MVC 全链路", "手册/第9卷-Web与Spring/06-Spring-MVC请求处理全链路.md", None),
        ("参数绑定、校验与统一响应", "手册/第9卷-Web与Spring/07-参数绑定与返回值处理.md", None),
        ("Service 事务边界与 AOP", "手册/第8卷-持久层JDBC与MyBatis/08-Spring事务与持久层整合.md", None),
        ("MyBatis 执行流程与 ResultMap", "手册/第8卷-持久层JDBC与MyBatis/04-MyBatis架构与执行流程.md", None),
        ("JDBC、连接池与 MySQL 体系结构", "手册/第8卷-持久层JDBC与MyBatis/01-JDBC基础与调用链.md", None),
    ]),
    ("高并发下单与秒杀", [
        ("入口限流与接口幂等", "手册/第9卷-Web与Spring/14-接口幂等与限流.md", None),
        ("缓存穿透、击穿与雪崩治理", "手册/第10卷-缓存与中间件/04-缓存三大问题.md", None),
        ("分布式锁、续期与 fencing token", "手册/第10卷-缓存与中间件/06-分布式锁.md", None),
        ("库存扣减、乐观锁与唯一索引兜底", "手册/第7卷-数据库/12-主从复制分库分表与高频实战.md", None),
        ("异步下单、可靠投递与消费幂等", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
        ("熔断、降级与服务拆分边界", "手册/第10卷-缓存与中间件/10-微服务概念地图.md", None),
    ]),
    ("缓存与数据库一致性", [
        ("事务提交与缓存操作顺序", "手册/第9卷-Web与Spring/08-事务边界与全局异常处理.md", None),
        ("Cache Aside：先更新 DB，再删缓存", "手册/第10卷-缓存与中间件/05-缓存与数据库一致性.md", "先更新 DB，再删缓存"),
        ("延迟双删的作用与失效窗口", "手册/第10卷-缓存与中间件/05-缓存与数据库一致性.md", "延迟双删"),
        ("删除失败重试、补偿与衍生 key", "手册/第10卷-缓存与中间件/05-缓存与数据库一致性.md", "删缓存失败"),
        ("Canal/Debezium 订阅 binlog", "手册/第10卷-缓存与中间件/05-缓存与数据库一致性.md", "订阅 binlog"),
        ("多级缓存、TTL 与最终一致监控", "手册/第10卷-缓存与中间件/05-缓存与数据库一致性.md", "多级缓存"),
        ("可靠消息与消费端幂等", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
    ]),
    ("接口突然变慢的分层排查", [
        ("Nginx RT、upstream 与状态码", "手册/第10卷-缓存与中间件/08-Nginx.md", None),
        ("线程池队列、线程数与拒绝策略", "手册/第5卷-并发编程/08-线程池完全解析.md", "执行流程"),
        ("CPU、GC 停顿、JFR 与火焰图", "手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md", None),
        ("缓存命中率、大 key 与淘汰", "手册/第10卷-缓存与中间件/03-过期删除与内存淘汰.md", None),
        ("EXPLAIN、慢日志与深分页", "手册/第7卷-数据库/11-慢查询优化与分页优化.md", None),
        ("超时、重试放大与下游容量", "手册/第10卷-缓存与中间件/10-微服务概念地图.md", None),
    ]),
    ("CPU、OOM 与死锁故障", [
        ("CPU 100%：线程定位与堆栈分析", "手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md", None),
        ("堆、元空间、直接内存与本地线程 OOM", "手册/第6卷-JVM与性能/02-运行时数据区.md", None),
        ("Heap Dump、MAT 与 Native Memory Tracking", "手册/第6卷-JVM与性能/08-性能诊断工具与线上排查.md", None),
        ("Java 死锁与线程池嵌套等待", "手册/第5卷-并发编程/12-死锁.md", None),
        ("MySQL 锁等待与死锁日志", "手册/第7卷-数据库/09-锁与死锁.md", None),
        ("容器 OOMKilled、137 与资源限制", "手册/第10卷-缓存与中间件/09-Docker.md", None),
    ]),
    ("消息可靠性与积压治理", [
        ("生产确认、Broker 持久化与副本", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
        ("消费成功后再 ACK", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
        ("去重、状态机与唯一索引幂等", "手册/第9卷-Web与Spring/14-接口幂等与限流.md", None),
        ("分区顺序与业务 key", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
        ("积压定位、扩容与临时转存", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
        ("重试上限、死信与人工补偿", "手册/第10卷-缓存与中间件/07-消息队列.md", None),
        ("至多一次、至少一次与恰好一次边界", "手册/第10卷-缓存与中间件/11-分布式基础.md", None),
    ]),
    ("认证、授权与 Web 安全", [
        ("Cookie、Session 与分布式 Session", "手册/第9卷-Web与Spring/13-会话与认证鉴权.md", None),
        ("JWT 签名、撤销、续期与敏感信息", "手册/第9卷-Web与Spring/13-会话与认证鉴权.md", None),
        ("Security 过滤器链与 RBAC", "手册/第9卷-Web与Spring/13-会话与认证鉴权.md", None),
        ("PreparedStatement 与 SQL 注入", "手册/第8卷-持久层JDBC与MyBatis/03-PreparedStatement与SQL注入.md", None),
        ("XSS、CSRF、CORS 与越权", "手册/第9卷-Web与Spring/01-HTTP协议与Servlet规范.md", None),
        ("日志脱敏、MDC 与敏感数据边界", "手册/专题A-工程化与语言进阶/04-日志与编码规范.md", None),
    ]),
    ("部署、扩容与分布式治理", [
        ("jar、systemd 与优雅停机", "手册/专题B-SQL与计算机基础/03-操作系统与Linux.md", None),
        ("Dockerfile、镜像分层与容器资源", "手册/第10卷-缓存与中间件/09-Docker.md", None),
        ("Nginx 健康检查与负载均衡", "手册/第10卷-缓存与中间件/08-Nginx.md", None),
        ("注册中心、配置中心、网关与熔断", "手册/第10卷-缓存与中间件/10-微服务概念地图.md", None),
        ("分布式 ID 与分布式事务", "手册/第10卷-缓存与中间件/11-分布式基础.md", None),
        ("CAP、PACELC、Raft 与脑裂", "手册/第10卷-缓存与中间件/11-分布式基础.md", None),
    ]),
    ("复盘、面试与实验验收", [
        ("JDK 8→21、Boot 2→3 与版本迁移", "手册/附录A-版本迁移对照表.md", None),
        ("按现象—原因—正确做法复盘易错点", "手册/附录B-易错点总表.md", None),
        ("按 L1～L4 训练面试追问", "手册/附录C-面试追问索引.md", None),
        ("命令、参数、配置与端口速查", "手册/附录D-速查手册.md", None),
        ("用 JDK 21 工程验证核心机制", "实验指南.md", None),
    ]),
]


def collect_pages(node):
    if isinstance(node, str):
        if node.endswith(".md"):
            yield node
    elif isinstance(node, list):
        for item in node:
            yield from collect_pages(item)
    elif isinstance(node, dict):
        for value in node.values():
            yield from collect_pages(value)


def group_index(path):
    if path in OVERVIEW_PAGES:
        return 0
    if any(path.startswith(f"手册/第{volume}卷-") for volume in range(1, 5)):
        return 1
    if path.startswith("手册/专题A-"):
        return 2
    if any(path.startswith(f"手册/第{volume}卷-") for volume in (5, 6)) or path.startswith("手册/专题B-"):
        return 3
    if any(path.startswith(f"手册/第{volume}卷-") for volume in (7, 8)):
        return 4
    if path.startswith("手册/第9卷-"):
        return 5
    if path.startswith("手册/第10卷-"):
        return 6
    if path.startswith("手册/附录"):
        return 7
    raise ValueError(f"未配置思维导图分类: {path}")


def plain_text(value):
    value = re.sub(r"!\[([^]]*)]\([^)]+\)", r"\1", value)
    value = re.sub(r"\[([^]]+)]\([^)]+\)", r"\1", value)
    value = re.sub(r"</?(?:code|strong|em|b|i|span|sub|sup|kbd|br|a)(?:\s+[^>]*)?>", "", value, flags=re.IGNORECASE)
    value = re.sub(r"[`*~]", "", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


@lru_cache(maxsize=None)
def page_text(path):
    return (DOCS_DIR / path).read_text(encoding="utf-8")


@lru_cache(maxsize=None)
def page_title(path):
    for line in page_text(path).splitlines():
        if line.startswith("# "):
            return html.escape(plain_text(line[2:]))
    return html.escape(Path(path).stem)


def page_href(path):
    if path == "index.md":
        return "../"
    return "../" + quote(path[:-3].strip("/") + "/", safe="/")


def display_heading(value):
    if re.match(r"^\d+\.\d+", value):
        return re.sub(r"^\d+\.\d+(?:\.\d+)*\s*", "", value)
    return re.sub(r"^\d+[.、]\s*", "", value)


def excluded_heading(value):
    return any(token in value for token in EXCLUDED_HEADINGS)


@lru_cache(maxsize=None)
def headings_for(path):
    headings = []
    stack = {}
    used_ids = set()
    in_code = False
    fence = ""
    for line in page_text(path).splitlines():
        fence_match = re.match(r"^(```|~~~)", line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_code:
                in_code = True
                fence = marker
            elif marker == fence:
                in_code = False
            continue
        if in_code:
            continue
        match = re.match(r"^(#{2,4})\s+(.+?)\s*#*\s*$", line)
        if not match:
            continue
        level = len(match.group(1))
        title = plain_text(match.group(2))
        ancestors = [stack[item] for item in sorted(stack) if item < level]
        stack[level] = title
        stack = {key: value for key, value in stack.items() if key <= level}
        anchor = unique(slugify(title, "-"), used_ids)
        if excluded_heading(title) or any(excluded_heading(parent) for parent in ancestors):
            continue
        headings.append({
            "level": level,
            "title": title,
            "display": display_heading(title),
            "anchor": anchor,
            "section": stack.get(2, title),
        })
    return headings


def meaningful_headings(path):
    headings = headings_for(path)
    result = []
    for index, heading in enumerate(headings):
        has_children = False
        for following in headings[index + 1:]:
            if following["level"] <= heading["level"]:
                break
            has_children = True
            break
        generic = any(token in heading["title"] for token in GENERIC_HEADINGS)
        if generic and has_children:
            continue
        result.append(heading)
    return result


def knowledge_group(heading):
    text = heading["section"] + " " + heading["title"]
    if re.search(r"坑|易错|失效|陷阱|风险|限制|边界|故障|排查|异常|死锁|泄漏", text):
        return "易错、失效与排障边界"
    if re.search(r"版本|迁移|演进|历史|JDK|Boot|新增|移除|差异", text):
        return "版本与演进"
    if re.search(r"用法|使用|实践|实战|对比|选型|配置|参数|部署|命令|模板|示例|操作|优化|调优", text):
        return "用法、对比与选型优化"
    return "概念、原理与机制"


@lru_cache(maxsize=None)
def conclusion_for(path):
    lines = page_text(path).splitlines()
    for index, line in enumerate(lines):
        if line.startswith(">") and "一句话结论" in line:
            quote_lines = [line]
            for following in lines[index + 1:]:
                if not following.startswith(">"):
                    break
                quote_lines.append(following)
            text = plain_text("\n".join(item.lstrip("> ") for item in quote_lines))
            return text.removeprefix("一句话结论").lstrip("：: ")
    return ""


def should_extract(path):
    name = Path(path).name
    if path.startswith("手册/附录"):
        return True
    if not (path.startswith("手册/第") or path.startswith("手册/专题")):
        return False
    return not name.startswith("00-") and "通关" not in name


def curated_href(path, topic):
    title = plain_text(topic).casefold()
    for heading in meaningful_headings(path):
        if title in heading["title"].casefold():
            return page_href(path) + "#" + quote(heading["anchor"], safe="")
    return page_href(path)


@lru_cache(maxsize=None)
def knowledge_for(path):
    grouped = OrderedDict()
    conclusion = conclusion_for(path)
    if conclusion:
        grouped["本章核心结论"] = [{
            "display": conclusion,
            "href": page_href(path),
            "conclusion": True,
        }]
    existing = {heading["display"] for heading in meaningful_headings(path)}
    curated = [plain_text(topic) for topic in CURATED_TOPICS.get(path, [])]
    curated = [topic for topic in curated if topic not in existing]
    if curated:
        grouped["本章关键主线"] = [{
            "display": topic,
            "href": curated_href(path, topic),
            "conclusion": False,
        } for topic in curated]
    for heading in meaningful_headings(path):
        group = knowledge_group(heading)
        grouped.setdefault(group, []).append({
            "display": heading["display"],
            "href": page_href(path) + "#" + quote(heading["anchor"], safe=""),
            "conclusion": False,
        })
    return grouped


def knowledge_count(path):
    return sum(len(points) for points in knowledge_for(path).values()) if should_extract(path) else 0


def leaf_html(path):
    return (
        '      <li class="mindmap-leaf">'
        f'<a class="mindmap-leaf-link" href="{page_href(path)}">'
        f'<span class="mindmap-label">{page_title(path)}</span></a></li>'
    )


def point_html(point):
    css = "mindmap-conclusion" if point["conclusion"] else "mindmap-point"
    return (
        f'        <li class="{css}">'
        f'<a class="mindmap-knowledge-link" href="{point["href"]}">'
        f'<span class="mindmap-label">{html.escape(point["display"])}</span></a></li>'
    )


def chapter_html(path):
    groups = knowledge_for(path)
    count = knowledge_count(path)
    lines = [
        '    <li class="mindmap-chapter">',
        '     <details data-mindmap-level="chapter">',
        f'      <summary><span class="mindmap-label"><a href="{page_href(path)}">{page_title(path)}</a></span>'
        f'<span class="mindmap-count">{count} 个知识点</span></summary>',
        "      <ul>",
    ]
    for group, points in groups.items():
        lines.extend([
            '      <li class="mindmap-knowledge-group">',
            f'       <span class="mindmap-group-label">{html.escape(group)}（{len(points)}）</span>',
            "       <ul>",
        ])
        lines.extend(point_html(point) for point in points)
        lines.extend(["       </ul>", "      </li>"])
    lines.extend(["      </ul>", "     </details>", "    </li>"])
    return lines


def page_node_html(path):
    return chapter_html(path) if should_extract(path) else [leaf_html(path)]


def section_html(parent, paths):
    intro = next((path for path in paths if Path(path).name.startswith("00-")), None)
    section_title = html.escape(parent.replace("-", " · ", 1))
    if intro is None:
        summary = section_title
    else:
        summary = f'<a href="{page_href(intro)}">{section_title}</a>'
    points = sum(knowledge_count(path) for path in paths)
    lines = [
        '    <li class="mindmap-volume">',
        '     <details data-mindmap-level="volume">',
        f'      <summary><span class="mindmap-label">{summary}</span>'
        f'<span class="mindmap-count">{len(paths)} 篇 / {points} 点</span></summary>',
        "      <ul>",
    ]
    for path in paths:
        if path != intro:
            lines.extend(page_node_html(path))
    lines.extend(["      </ul>", "     </details>", "    </li>"])
    return lines


def topic_href(path, keyword):
    if keyword is None:
        return page_href(path)
    for heading in headings_for(path):
        if keyword.casefold() in heading["title"].casefold():
            return page_href(path) + "#" + quote(heading["anchor"], safe="")
    raise ValueError(f"场景知识点找不到正文小节: {path} -> {keyword}")


def scenarios_html():
    lines = [
        f'            <li class="mindmap-category" style="--branch-color: {SCENARIO_COLOR}">',
        '              <details data-mindmap-level="category">',
        f'                <summary><span class="mindmap-label">系统设计与故障排查场景</span><span class="mindmap-count">{len(SCENARIOS)} 个场景</span></summary>',
        "                <ul>",
    ]
    for title, points in SCENARIOS:
        lines.extend([
            '    <li class="mindmap-scenario">',
            '     <details data-mindmap-level="chapter">',
            f'      <summary><span class="mindmap-label">{html.escape(title)}</span><span class="mindmap-count">{len(points)} 个节点</span></summary>',
            "      <ul>",
        ])
        for label, path, keyword in points:
            lines.extend(point_html({
                "display": label,
                "href": topic_href(path, keyword),
                "conclusion": False,
            }))
        lines.extend(["      </ul>", "     </details>", "    </li>"])
    lines.extend(["                </ul>", "              </details>", "            </li>"])
    return lines


def render(pages):
    grouped = [OrderedDict() for _ in GROUPS]
    for path in pages:
        index = group_index(path)
        parent = Path(path).parent.name
        grouped[index].setdefault(parent, []).append(path)
    content_points = sum(knowledge_count(path) for path in pages)
    scenario_points = sum(len(points) for _, points in SCENARIOS)
    total_points = content_points + scenario_points

    lines = [
        "# XMind 式思维导图",
        "",
        "> **一句话结论**：本页不只列目录，而是细化到每章的核心结论、原理机制、用法选型、版本演进和易错边界，并增加跨卷系统设计与排障场景。原有[知识图谱](知识图谱.md) 继续保留，用于查看学习依赖和推荐路径。",
        "",
        "## 使用方法",
        "",
        f"- 初始显示 {len(GROUPS) + 1} 个大类；展开卷和章节后可查看 {total_points} 个知识/场景节点。",
        "- “展开到章节”用于看知识结构；“展开全部”会展开所有知识点，适合全面复习。",
        "- 搜索同时覆盖章节名、核心结论、原理、选型、易错点和场景，例如“线程池”“MVCC”“延迟双删”；可用 `?kq=关键词` 分享搜索结果。",
        "- 点击章节名进入整章；点击知识点进入正文对应小节。打印功能打印当前展开视图，可选择保存为 PDF。",
        "- 页面骨架来自 `mkdocs.yml`，知识点提取自正文标题与核心结论，核心章节另有人工归纳主线，跨卷场景单独编排。内容更新后运行 `python scripts/generate_mindmap.py`。",
        "",
        f'<div class="mindmap-app" id="mindmap-app" data-total-pages="{len(pages)}" data-knowledge-points="{total_points}">',
        '  <div class="mindmap-toolbar" role="group" aria-label="思维导图操作">',
        '    <label class="mindmap-search-label">搜索知识点',
        '      <input id="mindmap-search" type="search" placeholder="输入原理、术语或故障，例如：延迟双删" autocomplete="off">',
        "    </label>",
        '    <button type="button" class="mindmap-button" data-mindmap-action="chapters">展开到章节</button>',
        '    <button type="button" class="mindmap-button" data-mindmap-action="expand">展开全部</button>',
        '    <button type="button" class="mindmap-button" data-mindmap-action="collapse">收起为大类</button>',
        '    <button type="button" class="mindmap-button" data-mindmap-action="fullscreen">全屏查看</button>',
        '    <button type="button" class="mindmap-button" data-mindmap-action="print">打印当前视图</button>',
        '    <span id="mindmap-search-status" class="mindmap-search-status" aria-live="polite"></span>',
        "  </div>",
        f'  <div class="mindmap-summary">共 {len(GROUPS) + 1} 个大类、{len(pages)} 篇内容、{total_points} 个知识/场景节点；正文中的自测题仍保留在对应章节。</div>',
        '  <div class="mindmap-scroll">',
        '    <ul class="mindmap-tree">',
        '      <li>',
        '        <details class="mindmap-root" open data-mindmap-level="root" data-default-open>',
        f'          <summary><span class="mindmap-label">Java 后端学习手册</span><span class="mindmap-count">{len(pages)} 篇 / {total_points} 点</span></summary>',
        "          <ul>",
    ]

    for index, (title, color, direct) in enumerate(GROUPS):
        sections = grouped[index]
        count = sum(len(paths) for paths in sections.values())
        points = sum(knowledge_count(path) for paths in sections.values() for path in paths)
        lines.extend(
            [
                f'            <li class="mindmap-category" style="--branch-color: {color}">',
                '              <details data-mindmap-level="category">',
                f'                <summary><span class="mindmap-label">{html.escape(title)}</span><span class="mindmap-count">{count} 篇 / {points} 点</span></summary>',
                "                <ul>",
            ]
        )
        for parent, paths in sections.items():
            if direct:
                for path in paths:
                    lines.extend(page_node_html(path))
            else:
                lines.extend(section_html(parent, paths))
        lines.extend(["                </ul>", "              </details>", "            </li>"])
    lines.extend(scenarios_html())
    lines.extend(
        [
            "          </ul>",
            "        </details>",
            "      </li>",
            "    </ul>",
            "  </div>",
            '  <noscript>脑图的展开和链接可直接使用；搜索、全屏和一键展开需要启用 JavaScript。</noscript>',
            "</div>",
            "",
            "## 继续学习",
            "",
            "- 按依赖关系学习：[全书知识图谱](知识图谱.md)。",
            "- 按周次学习：[31 周学习规划](Java后端学习规划.md)。",
            "- 运行配套代码：[最小实验指南](实验指南.md)。",
            "",
        ]
    )
    return "\n".join(line.rstrip() for line in lines)


def main():
    config = yaml.safe_load(CONFIG_FILE.read_text(encoding="utf-8"))
    pages = list(dict.fromkeys(collect_pages(config["nav"])))
    pages = [path for path in pages if path != SELF_PAGE]
    unknown_topics = set(CURATED_TOPICS) - set(pages)
    if unknown_topics:
        raise ValueError(f"核心主线指向未收录页面: {sorted(unknown_topics)}")
    for path in pages:
        if not (DOCS_DIR / path).is_file():
            raise FileNotFoundError(path)
    output = render(pages)
    if "--check" in sys.argv:
        if not OUTPUT_FILE.exists() or OUTPUT_FILE.read_text(encoding="utf-8") != output:
            raise SystemExit("思维导图不是最新内容，请运行 python scripts/generate_mindmap.py")
        print(f"思维导图已是最新，覆盖 {len(pages)} 篇内容")
        return
    OUTPUT_FILE.write_text(output, encoding="utf-8")
    print(f"已生成 {OUTPUT_FILE.relative_to(ROOT)}，覆盖 {len(GROUPS) + 1} 个大类、{len(pages)} 篇内容")


if __name__ == "__main__":
    main()
