"""Rebuild the original demo handouts. Requires Noto Sans SC and LibreOffice."""

from pathlib import Path
import sys

import pymupdf as pdf
from docx import Document
from docx.shared import Pt as WordPt
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server.documents import office_pdf, office_bin

out = ROOT / "samples"
out.mkdir(exist_ok=True)


def font_subset(weight):
    from fontTools import subset
    from fontTools.varLib.instancer import instantiateVariableFont
    from fontTools.ttLib import TTFont

    font = TTFont(r"C:\Windows\Fonts\NotoSansSC-VF.ttf")
    selector = subset.Subsetter()
    selector.populate(text=Path(__file__).read_text(encoding="utf-8") + "0123456789")
    selector.subset(font)
    dest = ROOT / ".runtime" / f"demo{weight}.ttf"
    instantiateVariableFont(font, {"wght": weight}, inplace=True)
    font.save(dest)
    return str(dest)


fonts = [font_subset(w) for w in (400, 700)]
blue, dark, gray = (0.105, 0.285, 0.625), (0.10, 0.14, 0.21), (0.36, 0.41, 0.51)
font_sizes = [pdf.Font(fontfile=f) for f in fonts]


def label(page, x, y, text, size=13, bold=0, color=dark, align=0):
    w = font_sizes[bold].text_length(text, fontsize=size)
    page.insert_text(
        (x - w * align, y),
        text,
        fontname="fb" if bold else "fr",
        fontfile=fonts[bold],
        fontsize=size,
        color=color,
    )


def paragraph(p, y, text, size=13, limit=366):
    line = ""
    for c in text:
        if line and font_sizes[0].text_length(line + c, fontsize=size) > limit:
            label(p, 32, y, line, size)
            line = ""
            y += 22
        line += c
    label(p, 32, y, line, size)
    return y + 22


def waterfall(p):
    label(p, 32, 75, "2.2   瀑布模型", 22, 1, blue)
    paragraph(
        p,
        108,
        "瀑布模型（Waterfall Model）是一种经典的软件过程模型。它将软件开发过程划分为若干个阶段，各阶段依次进行，前一阶段的输出是后一阶段的输入。",
    )
    for i, stage in enumerate(
        ["可行性研究", "需求分析", "软件设计", "编码实现", "软件测试", "运行维护"]
    ):
        x, y = 49 + i * 48, 186 + i * 35
        if i:
            line = (0.2, 0.405, 0.76)
            p.draw_polyline(
                [(x - 2, y - 10), (x - 2, y + 13), (x + 10, y + 13)],
                color=line,
                width=1.2,
            )
            p.draw_polyline(
                [(x + 5, y + 10), (x + 10, y + 13), (x + 5, y + 16)],
                fill=line,
                color=line,
                width=0.6,
            )
            p.draw_polyline(
                [(x + 53, y), (x + 53, y - 22), (x + 39, y - 22)],
                color=(0.52, 0.64, 0.8),
                width=1,
                dashes="[3 2] 0",
            )
            p.draw_polyline(
                [(x + 44, y - 25), (x + 39, y - 22), (x + 44, y - 19)],
                color=(0.52, 0.64, 0.8),
                width=0.95,
                closePath=False,
            )
        fill = (0.19 + i * 0.024, 0.39 + i * 0.037, 0.77 + i * 0.037)
        p.draw_rect((x + 10, y, x + 87, y + 26), color=None, fill=fill, radius=0.21)
        label(p, x + 48.5, y + 18, stage, 12, 1, (1, 1, 1), 0.5)
    label(p, 215, 416, "图 2-3    瀑布模型示意图", 11.4, 0, gray, 0.5)
    label(p, 32, 458, "2.2.1   模型特点", 16, 1, blue)
    for i, (title, detail) in enumerate(
        [
            ("阶段性", "各阶段有明确的任务和交付成果。"),
            ("顺序性", "上一阶段通过评审后再进入下一阶段。"),
            ("文档驱动", "以文档作为阶段评审和验收的依据。"),
        ]
    ):
        y = 488 + i * 28
        p.draw_circle((36, y - 4), 2.2, color=None, fill=blue)
        label(p, 48, y, title + "：", 12.5, 1)
        label(p, 48 + 12.5 * (len(title) + 1), y, detail, 12.5)


topics = [
    (
        "软件工程概述",
        "软件工程将系统化、规范化和可度量的方法应用于软件开发、运行和维护。",
    ),
    (
        "程序与软件",
        "软件包括程序、数据以及相关文档。文档描述需求、使用方式和系统设计。",
    ),
    ("软件危机", "软件危机常表现为进度延期、成本超支、质量难以保证和维护困难。"),
    (
        "软件质量",
        "可靠性反映系统在规定条件下持续正确工作的能力。可维护性关系到修改成本。",
    ),
    ("工程方法", "使用抽象和分解控制复杂性，通过逐步求精补充设计细节。"),
    ("软件生命周期", "典型活动包括可行性研究、需求分析、设计、编码、测试与维护。"),
    ("可行性研究", "可行性研究从技术、经济、操作等角度判断项目能否实施。"),
    ("项目估算", "规模估算是工作量、进度与成本估算的基础。估算应记录假设和风险。"),
    ("风险管理", "根据发生概率和影响评估风险，制定缓解措施并持续跟踪。"),
    ("软件过程", "软件过程描述构建、交付和维护软件所需的活动及其关系。"),
    (
        "2.1   过程模型",
        "过程模型是对软件过程的抽象，用来组织开发活动、明确角色与交付成果。",
    ),
    ("2.2   瀑布模型", ""),
    (
        "2.3   原型模型",
        "先快速构造原型，与用户沟通以澄清需求。抛弃式原型用于探索，演化式原型逐步成为产品。",
    ),
    (
        "2.4   增量模型",
        "增量模型将功能分批交付，每个增量都能提供可用功能，并吸收上一轮用户反馈。",
    ),
    (
        "2.5   螺旋模型",
        "螺旋模型以风险分析为核心，每一轮包括目标确定、风险评估、开发验证与下一轮规划。",
    ),
    ("2.6   敏捷开发", "敏捷开发强调短周期迭代、持续交付、客户协作与响应变化。"),
    (
        "需求分析",
        "需求分析明确用户希望系统提供的功能和约束。功能需求描述行为，非功能需求描述质量或限制。",
    ),
    ("用例建模", "用例刻画参与者与系统之间为达成特定目标而发生的交互。"),
    (
        "软件设计",
        "软件设计将需求转化为可实现的方案，包括体系结构、接口、数据和模块设计。",
    ),
    ("模块独立性", "高内聚指模块内部职责集中，低耦合指模块之间依赖较少。"),
    (
        "软件测试",
        "单元测试关注模块，集成测试关注接口，系统测试关注完整系统，验收测试面向用户需求。",
    ),
    (
        "黑盒与白盒",
        "黑盒测试依据输入输出和规格说明设计用例，白盒测试依据程序内部结构选择路径。",
    ),
    ("回归测试", "回归测试在软件变更后重新执行相关用例，检查原有功能是否受到影响。"),
    ("软件维护", "维护通常分为改正性维护、适应性维护、完善性维护和预防性维护。"),
]


def handout(name, pages):
    with pdf.open() as doc:
        for number, (title, body) in enumerate(pages, 1):
            p = doc.new_page(width=430, height=608)
            label(p, 32, 26, name, 10.5, 0, gray)
            chapter = "第 2 章    软件过程模型" if 10 <= number <= 16 else "课程讲义"
            label(p, 398, 26, chapter, 10.5, 0, gray, 1)
            p.draw_line((32, 36), (398, 36), color=(0.67, 0.75, 0.89), width=0.8)
            label(p, 215, 585, str(number), 11, 0, gray, 0.5)
            if number == 12:
                waterfall(p)
                continue
            label(p, 32, 75, title, 21, 1, blue)
            y = paragraph(p, 112, body)
            label(p, 32, y + 26, "课堂讨论", 15, 1, blue)
            paragraph(
                p,
                y + 55,
                f"以学校选课系统为例，结合“{title.split()[-1]}”讨论开发团队应如何安排工作，并说明你的理由。",
            )
            label(p, 32, y + 147, "学习笔记", 15, 1, blue)
            for row in range(6):
                p.draw_line(
                    (32, y + 190 + row * 35),
                    (398, y + 190 + row * 35),
                    color=(0.86, 0.89, 0.93),
                    width=0.65,
                )
        doc.save(out / (name + ".pdf"), garbage=4, deflate=True)


def slides(name, rows):
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(12), Inches(6.75)
    for i, (title, body) in enumerate(rows, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        shape = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, 0, 0, deck.slide_width, Inches(0.17)
        )
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(53, 100, 213)
        for y, text, size in [
            (
                0.55,
                f"软件工程    /    {name}                                            {i:02d}",
                16,
            ),
            (1.6, title, 34),
            (3, body, 23),
        ]:
            frame = slide.shapes.add_textbox(
                Inches(0.7), Inches(y), Inches(10.6), Inches(2.5)
            ).text_frame
            frame.word_wrap = True
            frame.text = text
            for para in frame.paragraphs:
                para.font.size = Pt(size)
                para.font.bold = size == 34
                para.font.name = "Microsoft YaHei"
                para.font.color.rgb = (
                    RGBColor(40, 83, 170) if size != 23 else RGBColor(38, 49, 68)
                )
                para.line_spacing = 1.4
    deck.save(out / (name + ".pptx"))


if __name__ == "__main__":
    handout("软件工程导论", topics)
    handout(
        "期末复习重点",
        topics[1:6]
        + [
            (
                "过程模型的选择",
                "瀑布模型适用于需求明确且稳定、技术成熟、需要严格文档和阶段审查的项目。需求变化频繁时，可以考虑原型模型或敏捷开发。",
            )
        ]
        + topics[16:19],
    )
    slides(
        "第2章 软件过程模型",
        topics[9:11]
        + topics[12:16]
        + [
            (
                "过程模型比较",
                "比较开发顺序、用户反馈时机、风险处理方式和项目适用条件。",
            ),
            (
                "瀑布模型的优缺点",
                "瀑布模型阶段划分清晰，便于计划与管理，文档完整，方便交接与维护。但需求变更成本高，用户反馈较晚，问题往往到测试阶段才暴露。",
            ),
        ],
    )
    slides(
        "第3章 需求分析",
        topics[16:18]
        + [
            ("需求获取", "访谈、问卷、现场观察和原型演示是常用的需求获取方法。"),
            ("需求验证", "检查需求的一致性、完整性、可行性和可验证性。"),
        ],
    )
    doc = Document()
    for i, (title, body) in enumerate(
        [
            ("基础概念", "简述软件工程的目标。如何理解软件的可维护性？"),
            ("需求分析", "写出选课系统的三个功能需求和两个非功能需求。"),
            (
                "模型选择",
                "试分析瀑布模型的主要优点与局限性。结合一个需求稳定的项目，说明采用该模型的理由。",
            ),
            ("软件测试", "设计一个测试用例，验证系统是否会拒绝重复选课。"),
        ],
        1,
    ):
        if i > 1:
            doc.add_page_break()
        doc.add_heading(f"软件工程习题集   /   练习 {i}", 1)
        doc.add_heading(title, 2)
        doc.add_paragraph().add_run(body).font.size = WordPt(15)
        doc.add_paragraph("答题区\n" + "\n\n".join(["_" * 50] * 8))
    doc.save(out / "软件工程习题集.docx")
    for path in list(out.glob("*.pptx")) + list(out.glob("*.docx")):
        office_pdf(path, office_bin())
