"""Build a clean, widescreen 11-slide PowerPoint deck for the CMPT 983 meme-coin presentation.

Uses simple, plain-English language throughout (minimal crypto/statistical jargon), embeds
the 5 verified high-DPI charts, and includes natural spoken notes on every slide.
"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path("/Users/aarish/Documents/MSCompSci/CMPT983/memecoin-results/outputs/presentation")
CHARTS = ROOT / "charts"
OUT_PPTX = ROOT / "CMPT983_Memecoin_Presentation.pptx"

# Cohesive palette matching the charts
NAVY = RGBColor(0x0F, 0x17, 0x2A)
SLATE = RGBColor(0x47, 0x55, 0x69)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT_BG = RGBColor(0xF8, 0xFA, 0xFC)
BORDER = RGBColor(0xE2, 0xE8, 0xF0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BLUE = RGBColor(0x25, 0x63, 0xEB)
BLUE_BG = RGBColor(0xEF, 0xF6, 0xFF)
TEAL = RGBColor(0x0D, 0x94, 0x88)
TEAL_BG = RGBColor(0xF0, 0xFD, 0xFA)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
RED = RGBColor(0xDC, 0x26, 0x26)
RED_BG = RGBColor(0xFE, 0xF2, 0xF2)
GREEN = RGBColor(0x05, 0x96, 0x69)

FONT = "Calibri"
TOTAL_SLIDES = 11


def new_slide(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def set_notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text.strip()


def add_rect(slide, left, top, width, height, fill, border=None, radius=0.04):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    if radius > 0:
        shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border is not None:
        shp.line.color.rgb = border
        shp.line.width = Pt(1.0)
    else:
        shp.line.fill.background()
    return shp


def add_textbox(slide, left, top, width, height, text="", size=14, bold=False, color=NAVY,
                align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    if text:
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = text
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
    return tb


def add_bullets(slide, left, top, width, height, items, size=14, color=NAVY, space_after=8):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.06)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.18
        if isinstance(item, tuple):
            prefix, body = item
            r0 = p.add_run()
            r0.text = "•  " + prefix
            r0.font.name = FONT
            r0.font.size = Pt(size)
            r0.font.bold = True
            r0.font.color.rgb = NAVY
            r1 = p.add_run()
            r1.text = body
            r1.font.name = FONT
            r1.font.size = Pt(size)
            r1.font.color.rgb = color
        else:
            r = p.add_run()
            r.text = "•  " + item
            r.font.name = FONT
            r.font.size = Pt(size)
            r.font.color.rgb = color
    return tb


def add_chrome(slide, slide_num, title, subtitle, pill_text, pill_color):
    add_rect(slide, 0, 0, 13.333, 0.08, NAVY, radius=0)
    pill = add_rect(slide, 10.65, 0.25, 2.25, 0.36, pill_color, radius=0.4)
    tf = pill.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = pill_text
    r.font.name = FONT
    r.font.size = Pt(11)
    r.font.bold = True
    r.font.color.rgb = WHITE

    add_textbox(slide, 0.55, 0.20, 9.9, 0.52, title, size=25, bold=True, color=NAVY)
    if subtitle:
        add_textbox(slide, 0.55, 0.72, 12.2, 0.34, subtitle, size=13, color=SLATE)
    add_rect(slide, 0.55, 1.09, 12.23, 0.015, BORDER, radius=0)
    add_textbox(slide, 0.55, 7.12, 9.5, 0.28,
                "CMPT 983 · October-2024 Meme Coins Followed Through November 2026",
                size=10, color=MUTED)
    add_textbox(slide, 11.5, 7.12, 1.28, 0.28, f"{slide_num} / {TOTAL_SLIDES}",
                size=10, bold=True, color=MUTED, align=PP_ALIGN.RIGHT)


def add_banner(slide, top, text, fill=BLUE_BG, accent=BLUE):
    add_rect(slide, 0.55, top, 12.23, 0.64, fill, border=BORDER, radius=0.08)
    add_rect(slide, 0.55, top, 0.09, 0.64, accent, radius=0)
    add_textbox(slide, 0.76, top + 0.06, 11.9, 0.52, text, size=13.5, bold=True, color=NAVY,
                valign=MSO_ANCHOR.MIDDLE)


def add_chart_fit(slide, img_path, box_left, box_top, box_w, box_h):
    from PIL import Image
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(box_w / iw, box_h / ih)
    w, h = iw * scale, ih * scale
    x = box_left + (box_w - w) / 2
    y = box_top + (box_h - h) / 2
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def add_stat_card(slide, left, top, width, height, big_num, label, sub, accent=BLUE, bg=LIGHT_BG):
    add_rect(slide, left, top, width, height, bg, border=BORDER, radius=0.06)
    add_rect(slide, left, top, width, 0.07, accent, radius=0)
    add_textbox(slide, left + 0.14, top + 0.16, width - 0.28, 0.52, big_num,
                size=26, bold=True, color=accent)
    add_textbox(slide, left + 0.14, top + 0.68, width - 0.28, 0.34, label,
                size=13, bold=True, color=NAVY)
    add_textbox(slide, left + 0.14, top + 1.00, width - 0.28, height - 1.08, sub,
                size=11.5, color=SLATE)


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # ------------------------------------------------------------------
    # SLIDE 1: Title & Two Separate Questions
    # ------------------------------------------------------------------
    s1 = new_slide(prs)
    add_rect(s1, 0, 0, 13.333, 2.95, NAVY, radius=0)
    add_textbox(s1, 0.70, 0.45, 11.9, 0.42, "CMPT 983 COURSE PROJECT",
                size=13, bold=True, color=RGBColor(0x93, 0xC5, 0xFD))
    add_textbox(s1, 0.70, 0.90, 11.9, 1.05,
                "Tracking October-2024 Meme Coins Over Two Years",
                size=34, bold=True, color=WHITE)
    add_textbox(s1, 0.70, 1.92, 11.9, 0.50,
                "Two separate studies: Two-Year Status Prediction (4 blockchains) & Trading Duration (Ethereum)",
                size=16, color=RGBColor(0xCB, 0xD5, 0xE1))
    add_textbox(s1, 0.70, 2.45, 11.9, 0.35,
                "Aarish Kapila · Dhwani · Arora   |   November 2026",
                size=13, color=RGBColor(0x94, 0xA3, 0xB8))

    add_rect(s1, 0.70, 3.35, 5.75, 3.25, BLUE_BG, border=BORDER, radius=0.05)
    add_rect(s1, 0.70, 3.35, 5.75, 0.10, BLUE, radius=0)
    add_textbox(s1, 0.95, 3.60, 5.25, 0.40, "STUDY A · Two-Year Status Prediction",
                size=17, bold=True, color=BLUE)
    add_bullets(s1, 0.95, 4.10, 5.25, 2.35, [
        ("Question: ", "Can Oct 2024 market stats + archived websites (read by LLMs) predict which coins still pass two Nov 2026 trading checks?"),
        ("Scope: ", "20,692 coins across Solana, BSC, Ethereum & Base; 896 verified Oct websites (448 test coins, exploratory)."),
    ], size=13.5, space_after=10)

    add_rect(s1, 6.88, 3.35, 5.75, 3.25, TEAL_BG, border=BORDER, radius=0.05)
    add_rect(s1, 6.88, 3.35, 5.75, 0.10, TEAL, radius=0)
    add_textbox(s1, 7.13, 3.60, 5.25, 0.40, "STUDY B · Ethereum Duration & Comebacks",
                size=17, bold=True, color=TEAL)
    add_bullets(s1, 7.13, 4.10, 5.25, 2.35, [
        ("Question: ", "Among active Ethereum coins, how long until a first 30-day quiet spell (<$100/day)—and are comebacks real revivals or single-trade blips?"),
        ("Scope: ", "500 random Ethereum coins (498 complete), 762 days of exact Uniswap V2+V3 WETH trades."),
    ], size=13.5, space_after=10)

    add_textbox(s1, 0.70, 6.82, 11.9, 0.35,
                "Design rule: Study A and Study B answer different questions with different data—their claims stay strictly separate.",
                size=12, bold=True, color=SLATE, align=PP_ALIGN.CENTER)
    set_notes(s1, """[0:45] Hi everyone. Today we're presenting our two-year study of October-2024 meme coins followed through November 2026. Rather than mash everything into one messy question, we ran two separate studies on the same starting list. Study A asks a prediction question across four blockchains: can October 2024 market numbers and archived websites read by language models predict which coins are still actively listed two years later? Study B zooms in on Ethereum's public trade ledger to measure how long active coins trade before going quiet for 30 straight days, and whether they actually stay quiet afterward.""")

    # ------------------------------------------------------------------
    # SLIDE 2: Crypto & Metrics in 60 Seconds
    # ------------------------------------------------------------------
    s2 = new_slide(prs)
    add_chrome(s2, 2, "Crypto & Metrics in 60 Seconds",
               "Plain-English definitions of every term used in this talk", "BASICS", SLATE)

    cards = [
        (0.55, 1.32, BLUE, BLUE_BG, "1. Blockchain & Meme Coins",
         "A blockchain (Ethereum, Solana, BSC, Base) is a public digital ledger that records every trade permanently. Meme coins are internet-culture coins anyone can launch in minutes."),
        (6.80, 1.32, TEAL, TEAL_BG, "2. Automated Pools (Uniswap & WETH)",
         "Instead of a broker, Uniswap uses automated vending-machine pools holding a meme coin and WETH (Ethereum's main currency, Ether, in a standard tradeable form)."),
        (0.55, 3.60, AMBER, AMBER_BG, "3. Swaps, Daily Volume & Liquidity",
         "One trade is a swap. Daily volume is total USD traded in a day (active = ≥$100/day). Liquidity is money sitting in the pool; small pools cause big price jumps ('slippage')."),
        (6.80, 3.60, RED, RED_BG, "4. Quiet Spell ≠ 'Death' & Our Metrics",
         "30 straight days below $100/day on Uniswap V2+V3 WETH is a quiet spell—never 'death' or a coin lifetime. Study A uses AP/AUROC; Study B uses Kaplan–Meier curves (properly keeps coins still active at the end)."),
    ]
    for x, y, acc, bg, heading, body in cards:
        add_rect(s2, x, y, 5.98, 2.02, bg, border=BORDER, radius=0.05)
        add_rect(s2, x, y, 0.10, 2.02, acc, radius=0)
        add_textbox(s2, x + 0.26, y + 0.18, 5.55, 0.42, heading, size=16.5, bold=True, color=acc)
        add_textbox(s2, x + 0.26, y + 0.66, 5.55, 1.25, body, size=13.5, color=NAVY)

    add_banner(s2, 5.95,
               "Why define this up front? Going quiet on Uniswap does not mean a coin is dead—152 of 155 quiet Ethereum coins traded ≥$100 again later.",
               fill=LIGHT_BG, accent=NAVY)
    set_notes(s2, """[1:15] Before we show any results, here is all the background you need in 60 seconds. A blockchain like Ethereum is just a public digital ledger recording every trade. Meme coins mostly trade on Uniswap, an automated marketplace where pools act like vending machines swapping a meme coin against Ethereum's main currency, WETH. One trade is a swap, and we call a day active at $100 or more. Crucially, 30 straight days below $100 is a quiet spell, never 'death'—almost all of them trade again later. Study A scores predictions with AP and AUROC; Study B tracks time-to-quiet-spell with Kaplan-Meier curves.""")

    # ------------------------------------------------------------------
    # SLIDE 3: Starting Dataset & Project Design
    # ------------------------------------------------------------------
    s3 = new_slide(prs)
    add_chrome(s3, 3, "Starting Dataset & Two-Year Study Design",
               "Both studies begin from MemeChain (Mongardini & Mei, 2026), an October 2024 meme-coin snapshot",
               "DATA & DESIGN", SLATE)

    add_stat_card(s3, 0.55, 1.32, 2.85, 1.55, "20,692", "Starting Meme Coins", "Active coins in Oct 2024 across 4 blockchains", BLUE, LIGHT_BG)
    add_stat_card(s3, 3.68, 1.32, 2.85, 1.55, "25 months", "Follow-Up Window", "Oct 2024 → Nov 2026 (762 days in Study B)", TEAL, LIGHT_BG)
    add_stat_card(s3, 6.81, 1.32, 2.85, 1.55, "$0 budget", "Fully Free & Reproducible", "No paid APIs or trial credits; rules locked upfront", GREEN, LIGHT_BG)
    add_stat_card(s3, 9.94, 1.32, 2.84, 1.55, "4 chains", "Chain Breakdown", "Solana 10,468 · BSC 7,497\nEthereum 2,107 · Base 620", SLATE, LIGHT_BG)

    add_rect(s3, 0.55, 3.15, 5.95, 3.65, LIGHT_BG, border=BORDER, radius=0.05)
    add_rect(s3, 0.55, 3.15, 5.95, 0.08, BLUE, radius=0)
    add_textbox(s3, 0.80, 3.35, 5.45, 0.40, "Study A · 4-Chain Status Prediction", size=16, bold=True, color=BLUE)
    add_bullets(s3, 0.80, 3.82, 5.45, 2.80, [
        ("Inputs (Oct 2024): ", "6 basic market numbers + independently verified Oct 2024 websites (896 coins)."),
        ("Outcome (Nov 2026): ", "Two live DEX Screener checks ~8 days apart (≥$100/day volume & ≥$1,000 liquidity on both)."),
        ("Models: ", "Simple baseline vs. LLMs trained before Oct 2024 (Qwen2.5-7B, FinGPT, FinBERT, TF-IDF)."),
        ("Fairness guards: ", "No website shared across train/test; controls hiding coin names or page text."),
    ], size=13, space_after=7)

    add_rect(s3, 6.83, 3.15, 5.95, 3.65, LIGHT_BG, border=BORDER, radius=0.05)
    add_rect(s3, 6.83, 3.15, 5.95, 0.08, TEAL, radius=0)
    add_textbox(s3, 7.08, 3.35, 5.45, 0.40, "Study B · Ethereum On-Chain Duration", size=16, bold=True, color=TEAL)
    add_bullets(s3, 7.08, 3.82, 5.45, 2.80, [
        ("Sample: ", "500 random Ethereum coins (chosen without looking at 2026 status; 498 complete)."),
        ("Trade Records: ", "Every Uniswap V2+V3 WETH swap (Oct 2024 – Nov 2026) via free Etherscan + DefiLlama ETH prices."),
        ("Measurement: ", "Kaplan–Meier time to first 30-day quiet spell <$100/day (198 active starting coins)."),
        ("Discipline: ", "Every analysis rule locked in a read-only file before running the code."),
    ], size=13, space_after=7)
    set_notes(s3, """[1:00] Both studies start from MemeChain, a published October 2024 snapshot of 20,692 meme coins across Solana, BSC, Ethereum, and Base—followed for 25 months to November 2026 on a $0 budget. Study A uses October market numbers, verified October websites, and two November 2026 listing checks across all four chains. Study B picks 500 Ethereum coins at random—without checking if they survived to 2026—and pulls every single trade directly from Ethereum's public ledger over 762 days.""")

    # ------------------------------------------------------------------
    # SLIDE 4: Data Challenges & How We Overcame Them
    # ------------------------------------------------------------------
    s4 = new_slide(prs)
    add_chrome(s4, 4, "Data Challenges & How We Overcame Them",
               "Testing every data source caught date leakage, broken shortcuts, and missing-data bias",
               "CHALLENGES", AMBER)

    chal = [
        (0.55, RED_BG, RED, "1. Website Date Leakage (Study A)",
         "Bundled 6,776 HTML files had Nov 2024 dates → set them aside; rebuilt 896 verified Oct 2024 pages from web archives."),
        (4.71, AMBER_BG, AMBER, "2. Daily-Summary Shortcut Failed (Study B)",
         "Free daily summary tables ('candles') failed 4 of 5 accuracy checks → rejected shortcut; used exact Ethereum trade logs."),
        (8.87, BLUE_BG, BLUE, "3. Missing-Data Bias (Study B)",
         "Early download limits dropped busy pools (median 183 → 259 days) → finished 498/500 coins with locked rules."),
    ]
    for x, bg, acc, h, b in chal:
        add_rect(s4, x, 1.24, 3.91, 1.48, bg, border=BORDER, radius=0.05)
        add_rect(s4, x, 1.24, 3.91, 0.07, acc, radius=0)
        add_textbox(s4, x + 0.14, 1.36, 3.63, 0.36, h, size=12.5, bold=True, color=acc)
        add_textbox(s4, x + 0.14, 1.72, 3.63, 0.94, b, size=11.5, color=NAVY)

    add_chart_fit(s4, CHARTS / "02_study_b_cohort_and_ts_gate.png", 0.55, 2.82, 12.23, 4.18)
    set_notes(s4, """[2:00] Getting clean, trustworthy data on a $0 budget was half the project. Three big challenges: First, all 6,776 HTML files bundled with MemeChain had November 2024 timestamps, so we set them aside and rebuilt 896 verified October pages from Common Crawl and Wayback, making sure no website appeared in both train and test. Second, to expand cheaply beyond Ethereum, we tested free daily summary tables ('candles') from Trading Strategy against 94 of our complete Ethereum pools (right chart)—it failed 4 of 5 checks, missing 9% of trade days, dropping 127 active $100+ days, undercounting trades on 22% of days, with errors up to $854 vs $9. Even though its 30-day median happened to match on busy pools (a sneaky trap!), we rejected it and went deep on exact Ethereum logs. Third, early download limits dropped our busiest pools and biased the median down from 259 to 183 days; completing 498 of 500 random coins (left chart) fixed that.""")

    # ------------------------------------------------------------------
    # SLIDE 5: Study A — Two-Year Status & Market Baseline
    # ------------------------------------------------------------------
    s5 = new_slide(prs)
    add_chrome(s5, 5, "Study A: Two-Year Status & Market Baseline",
               "Only 1.6% of all 20,692 coins passed both Nov 2026 checks; basic October stats already rank them well",
               "STUDY A", BLUE)

    add_stat_card(s5, 0.55, 1.32, 2.85, 1.68, "333 / 20,692", "Passed Both Checks (1.6%)",
                  "≥$100/day volume & ≥$1,000 liquidity on Nov 15/16 AND Nov 23", BLUE, BLUE_BG)
    add_stat_card(s5, 3.68, 1.32, 2.85, 1.68, "18,840", "No Listed Pool Found",
                  "Not proof a coin stopped forever; 255 passed one check only", SLATE, LIGHT_BG)
    add_stat_card(s5, 6.81, 1.32, 2.85, 1.68, "0.811", "Full-Cohort AUROC",
                  "6 October market numbers alone (AP 0.319; grouped by website)", GREEN, LIGHT_BG)
    add_stat_card(s5, 9.94, 1.32, 2.84, 1.68, "896 → 448", "Verified Oct Websites",
                  "148 train · 300 val · 448 test (20 passing sites = 4.5%)", AMBER, AMBER_BG)

    add_rect(s5, 0.55, 3.28, 5.95, 2.45, LIGHT_BG, border=BORDER, radius=0.05)
    add_textbox(s5, 0.80, 3.44, 5.45, 0.38, "Frozen Website Test Set (Zero Leakage)", size=15, bold=True, color=NAVY)
    add_bullets(s5, 0.80, 3.88, 5.45, 1.75, [
        ("Archive sources: ", "567 Wayback Machine + 329 Common Crawl pages verified in Oct 2024."),
        ("Strict split: ", "148 train · 300 validation · 448 test (no website shared across splits)."),
        ("Why exploratory: ", "20 passing test sites meets our minimum floor (20) but is below target (30)."),
    ], size=13, space_after=8)

    add_rect(s5, 6.83, 3.28, 5.95, 2.45, LIGHT_BG, border=BORDER, radius=0.05)
    add_textbox(s5, 7.08, 3.44, 5.45, 0.38, "Threshold Checks & Scope Note", size=15, bold=True, color=NAVY)
    add_bullets(s5, 7.08, 3.88, 5.45, 1.75, [
        ("Other cutoffs (all 20,692 coins): ", "405 pass at $50/$500; 333 at $100/$1,000; 259 at $250/$2,500."),
        ("Archive coverage gap: ", "56% of passing coins had archived pages vs. 29% of others—results apply to this website subset only."),
        ("Separate baseline: ", "Full-cohort AP (0.319) isn't directly comparable to the 4.5%-passing test set."),
    ], size=13, space_after=8)

    add_banner(s5, 6.02,
               "Next step: Before touching the 448 test coins, validation chose Qwen2.5-7B zero-shot (AP 0.100) as our best LLM text model.",
               fill=BLUE_BG, accent=BLUE)
    set_notes(s5, """[1:00] Starting with Study A, we checked all 20,692 coins twice on DEX Screener about a week apart in November 2026. Only 333 coins—1.6%—passed both checks ($100+ daily volume and $1,000+ liquidity). Using just six basic October market numbers—like market size, volume, and coin age—already ranks the full cohort well at AUROC 0.811 and AP 0.319. To test whether websites add value, we split our 896 verified October websites into 148 train, 300 validation, and 448 test coins with zero overlap. With 20 passing test sites (above floor 20, below target 30), we treat the LLM results as exploratory.""")

    # ------------------------------------------------------------------
    # SLIDE 6: Study A — Did LLM Website Reading Help?
    # ------------------------------------------------------------------
    s6 = new_slide(prs)
    add_chrome(s6, 6, "Study A: Did LLM Website Reading Help?",
               "Blending in the best LLM website score lowered both AP (−0.199) and AUROC (−0.101) on the 448 test coins",
               "STUDY A", BLUE)

    add_chart_fit(s6, CHARTS / "01_study_a_models.png", 0.55, 1.22, 12.23, 4.95)
    add_banner(s6, 6.26,
               "Why did it drop? Qwen2.5 alone guessed near random chance (AP 0.041), so a 50/50 average diluted the strong market numbers. FinGPT, ICL, RAG, and name/text controls all showed no clear gain.",
               fill=RED_BG, accent=RED)
    set_notes(s6, """[1:45] Here is the main Study A result on the 448 test coins, using only models trained before October 2024. The top blue bar shows the six October market numbers alone: AP 0.278 (about 6x better than guessing) and AUROC 0.735. Adding the best website LLM (Qwen2.5-7B zero-shot, red bar) lowered AP to 0.080 and AUROC to 0.634. Why? Look at the bottom bar: Qwen2.5 reading websites alone scored AP 0.041—essentially random guessing—so averaging it 50/50 with the market ranking diluted the market numbers. FinGPT, few-shot examples, RAG, and controls hiding the website text or coin name all showed no clear improvement. This shows text didn't help here, not that text can never help.""")

    # ------------------------------------------------------------------
    # SLIDE 7: Study B — How Long Before Going Quiet?
    # ------------------------------------------------------------------
    s7 = new_slide(prs)
    add_chrome(s7, 7, "Study B: How Long Before Going Quiet?",
               "Kaplan–Meier curve across 198 active Ethereum coins (Uniswap V2+V3 WETH pools)",
               "STUDY B", TEAL)

    add_chart_fit(s7, CHARTS / "03_study_b_km_pooled.png", 0.55, 1.18, 12.23, 5.05)
    add_banner(s7, 6.30,
               "Very stable results: $95 / $105 cutoffs give 270 / 262 days; Uniswap V2 alone gives 259 days (V3 had 0 volume for 327 of 397 active coins); ≥2 trades/day gives 244 days.",
               fill=TEAL_BG, accent=TEAL)
    set_notes(s7, """[1:45] Now Study B: across 498 complete random Ethereum coins, 198 were active ($100+ day) during our starting week of Oct 8-14, 2024. Following all 198 across Uniswap V2+V3 WETH pools for 762 days, this Kaplan-Meier curve tracks time to a first 30-day quiet spell (<$100/day). The 43 coins that never went quiet stay properly counted ('right-censored'). The median is 259 days (~8 to 9 months, 95% CI 193-392). Even simpler: 63% had no 30-day quiet spell at 6 months, 45% at 1 year, and 22% (43/198) over the full two years. Moving the dollar cutoff ($95/$105), using V2 alone (259 days), or requiring 2+ trades/day (244 days) gives the same picture.""")

    # ------------------------------------------------------------------
    # SLIDE 8: Study B — Quiet Is Not Permanent (Comebacks)
    # ------------------------------------------------------------------
    s8 = new_slide(prs)
    add_chrome(s8, 8, "Study B: Quiet Is Not Permanent — Almost Every Coin Came Back",
               "152 of 155 coins that went quiet for 30 days traded ≥$100 again—then 143 went quiet again",
               "STUDY B", TEAL)

    add_stat_card(s8, 0.55, 1.24, 3.85, 1.32, "152 / 155 (98%)", "Traded ≥$100 Again",
                  "Median 16.5 days later (middle half: 6–44 days)", BLUE, BLUE_BG)
    add_stat_card(s8, 4.74, 1.24, 3.85, 1.32, "143 / 152 (94%)", "Went Quiet a 2nd Time",
                  "Median 49–50 days after returning (95% CI: 40–59)", AMBER, AMBER_BG)
    add_stat_card(s8, 8.93, 1.24, 3.85, 1.32, "46 / 48 (96%)", "1-Month Rule Misclassified",
                  "Previously active coins flagged Dec '24–Jan '25 traded again", RED, RED_BG)

    add_chart_fit(s8, CHARTS / "04_study_b_daily_active.png", 0.55, 2.66, 12.23, 4.35)
    set_notes(s8, """[1:15] Here was our biggest surprise: going quiet for 30 days almost never meant trading stopped for good. 152 of 155 quiet coins traded $100+ again typically within 16.5 days, and 143 of those went quiet for another 30 days within ~7 weeks. The chart explains why rolling activity looks higher than daily activity: at the two-year mark, 45% traded at least once in the final month (blue), but only 14% reached $100 on day 762 itself (orange). Likewise, a 1-month inactivity check from Dec 2024 to Jan 2025 flagged 48 previously active coins—and 46 of 48 traded again.""")

    # ------------------------------------------------------------------
    # SLIDE 9: Study B — Real Revivals or Single-Trade Blips?
    # ------------------------------------------------------------------
    s9 = new_slide(prs)
    add_chrome(s9, 9, "Study B: Real Revivals or Single-Trade Blips?",
               "Locked follow-up check: comebacks happen repeatedly, but are far thinner and single-trade heavy",
               "STUDY B", TEAL)

    add_chart_fit(s9, CHARTS / "05_study_b_returns_blips.png", 0.55, 1.22, 12.23, 4.95)
    add_banner(s9, 6.26,
               "Takeaway: Comebacks recur (median 16 active days across 4 episodes), yet 38% of first comeback days are just 1 trade vs. 13% pre-quiet and 3% in steady coins. (1 trade ≠ proven wash trading.)",
               fill=AMBER_BG, accent=AMBER)
    set_notes(s9, """[1:30] Are those 152 comebacks real revivals or one-trade blips? Our locked check on the exact swaps shows it's both. Right chart: they are NOT one-off flukes—returning coins logged a median of 16 more active $100+ days across 4 comeback episodes (only 10 had just 1 day). Left chart: however, comeback days are much thinner—38% of first comeback days and 31% of all post-quiet active days came from literally one trade, and over half of first comeback days had one trade making up 80%+ of daily volume—vs. 13% before going quiet and 3% in the 43 steady coins. Note: 1 trade measures concentration, not who traded or wash trading.""")

    # ------------------------------------------------------------------
    # SLIDE 10: Limitations, Trading Risks & Future Work
    # ------------------------------------------------------------------
    s10 = new_slide(prs)
    add_chrome(s10, 10, "Limitations, Trading Risks & Future Work",
               "Clear boundaries of what our verified data supports—and real bottlenecks for extensions",
               "DISCUSSION", SLATE)

    add_rect(s10, 0.55, 1.32, 5.95, 5.45, LIGHT_BG, border=BORDER, radius=0.05)
    add_rect(s10, 0.55, 1.32, 5.95, 0.08, NAVY, radius=0)
    add_textbox(s10, 0.80, 1.52, 5.45, 0.40, "Scope Boundaries (What We Do Not Claim)", size=16.5, bold=True, color=NAVY)
    add_bullets(s10, 0.80, 2.02, 5.45, 4.60, [
        ("Study A is exploratory: ", "20 passing test sites on the verified website subset; text didn't help here, not proof text can never help."),
        ("Venue & date scope (Study B): ", "Uniswap V2+V3 WETH pools only through Nov 15, 2026—not centralized exchanges (like Coinbase), Uniswap V4, or other chains."),
        ("Not coin lifetimes or 'death': ", "Quiet spells are slowdowns on Uniswap; 42% (125–126 of 300) of coins quiet in week 1 still had later ≥$100 days."),
        ("No trader-identity claims: ", "Our trade records store time and ETH amount—not who traded or why, so single-trade days ≠ proven wash trading."),
    ], size=13, space_after=11)

    add_rect(s10, 6.83, 1.32, 5.95, 5.45, BLUE_BG, border=BORDER, radius=0.05)
    add_rect(s10, 6.83, 1.32, 5.95, 0.08, BLUE, radius=0)
    add_textbox(s10, 7.08, 1.52, 5.45, 0.40, "Next Directions & Real-World Bottlenecks", size=16.5, bold=True, color=BLUE)
    add_bullets(s10, 7.08, 2.02, 5.45, 4.60, [
        ("Why no profit backtest yet: ", "Our Ethereum records store daily trading volume—not token prices, buy-vs-sell direction, slippage, or transaction fees."),
        ("Trading-risk warning from our data: ", "With 38% of first comebacks coming from a single trade (and earlier spot checks showing sells as well as buys), fees and slippage make naive strategies risky."),
        ("Reddit / Twitter sentiment: ", "Our text data are verified Oct 2024 websites. Checking 13,039 posts from a public Reddit archive (r/memecoins, Oct–Nov 2024) found 70% removed spam, mostly Solana (only 17 Uniswap mentions), and just 1 of 500 Ethereum coins matched by address."),
        ("High-value future work: ", "Tracking when pool money is pulled out ('quiet but tradeable' vs. 'drained pool'), plus full price-aware backtesting."),
    ], size=12.6, space_after=10)
    set_notes(s10, """[1:00] To be clear about limits: Study A is exploratory with 20 passing sites, and Study B covers Ethereum Uniswap V2+V3 WETH pools through Nov 2026—not centralized exchanges like Coinbase, not other chains, and never full coin lifetimes. On trading and backtesting: our records store daily ETH volume rather than token prices, buy-vs-sell direction, slippage, or transaction fees—and our 38% single-trade comeback finding warns why naive backtests are risky. On Reddit/Twitter sentiment: we used verified October project websites; checking 13,039 posts from a public Reddit archive (r/memecoins, Oct-Nov 2024) found 70% removed spam, mostly Solana (17 Uniswap mentions), and just 1 of 500 Study B coins matched by address. Tracking when money is pulled from pools plus full trade prices is strong future work.""")

    # ------------------------------------------------------------------
    # SLIDE 11: Key Takeaways & References
    # ------------------------------------------------------------------
    s11 = new_slide(prs)
    add_chrome(s11, 11, "Key Takeaways & References",
               "Three main findings from our two verified studies", "WRAP-UP", NAVY)

    takeaways = [
        (1.36, BLUE, BLUE_BG, "1. Simple October market numbers beat LLM website scores (Study A)",
         "On 448 test coins with verified October websites, 6 basic market stats reached AP 0.278 and AUROC 0.735; averaging in near-chance Qwen2.5 scores dropped AP by 0.199."),
        (2.74, TEAL, TEAL_BG, "2. Active Ethereum meme coins trade ~8–9 months before a first quiet spell (Study B)",
         "Across 198 active Ethereum coins on Uniswap V2+V3 WETH pools, median time to a first 30-day quiet spell (<$100/day) was 259 days (63% clear at 6 mo, 45% at 1 yr, 22% at 2 yr)."),
        (4.12, AMBER, AMBER_BG, "3. Quiet is not gone—but comebacks are thin, and checking raw data matters",
         "152 of 155 quiet coins traded ≥$100 again, yet 31% of post-quiet active days came from a single trade. Checking raw blockchain records caught major errors hidden by free daily summaries."),
    ]
    for y, acc, bg, h, b in takeaways:
        add_rect(s11, 0.55, y, 12.23, 1.18, bg, border=BORDER, radius=0.05)
        add_rect(s11, 0.55, y, 0.10, 1.18, acc, radius=0)
        add_textbox(s11, 0.80, y + 0.12, 11.8, 0.36, h, size=15.5, bold=True, color=acc)
        add_textbox(s11, 0.80, y + 0.50, 11.8, 0.60, b, size=13, color=NAVY)

    add_rect(s11, 0.55, 5.54, 12.23, 1.38, LIGHT_BG, border=BORDER, radius=0.05)
    add_textbox(s11, 0.78, 5.64, 11.8, 0.30, "References & Disclosure", size=12.5, bold=True, color=NAVY)
    add_textbox(s11, 0.78, 5.95, 11.8, 0.90,
                "• Mongardini & Mei (2026), MemeChain (arXiv:2601.22185)   • Kaplan & Meier (1958), JASA (doi:10.1080/01621459.1958.10501452)\n"
                "• Gatabazi & Kabera (2022), Economies (doi:10.3390/economies10030060)\n"
                "• AI-use note: [Confirm final 1-line team disclosure with Aarish, Dhwani & Arora before presenting.]",
                size=11.5, color=SLATE)
    set_notes(s11, """[0:45] To sum up: First, in Study A, six simple October market numbers carried real predictive signal (AP 0.278, AUROC 0.735), while blending in near-chance LLM website scores dragged performance down. Second, in Study B, active Ethereum meme coins took a median of 259 days (~8-9 months) to hit a first 30-day quiet spell across Uniswap V2+V3 WETH pools, and 22% never did over two years. Third, quiet does not mean gone—152 of 155 came back, yet nearly a third of post-quiet active days came from a single trade—and checking raw blockchain records caught major errors hidden by free daily summaries. Thank you, happy to take questions!""")

    prs.save(str(OUT_PPTX))
    print(f"Saved {len(prs.slides)}-slide presentation to {OUT_PPTX} ({OUT_PPTX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
