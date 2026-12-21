"""
신호 괴리율(Signal Gap) 분석을 위한 3자 교차 검증 RSS 수집기 (Packet C 연동)
- 관영 매체(공식 서사)와 망명/독립 언론 간의 논조 차이를 분석하기 위한 원시 텍스트 수집.
- config/source_registry/ (government_sources.yaml, local_media_feeds.yaml)의
  source_id, relationship_role(competitor_adversary_axis / other), packet(C / legacy) 및
  수집 영수증(receipt_latest.json)을 함께 보존한다.
- 이 수집기는 원시 센서 데이터만 저장하며 Alert Level이나 verification_state를 판정하지 않는다.
"""

import os
import json
import hashlib
import argparse
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import feedparser
import csv
import requests
import sys
import re
import yaml

try:
    from bs4 import BeautifulSoup
    def clean_html(raw_html):
        if not raw_html:
            return ""
        soup = BeautifulSoup(raw_html, "html.parser")
        return soup.get_text(separator=" ", strip=True)
except ImportError:
    def clean_html(raw_html):
        if not raw_html:
            return ""
        clean = re.sub(r"<[^>]+>", " ", raw_html)
        return " ".join(clean.split())

sys.stdout.reconfigure(encoding='utf-8')

# 폴더 설정
PROJECT_ROOT = Path(__file__).parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "signal_gap"
DATA_DIR.mkdir(parents=True, exist_ok=True)
RAW_REF = "data/signal_gap/rss_signal_gap_latest.csv"
REGISTRY_PATHS = (
    PROJECT_ROOT / "config" / "source_registry" / "local_media_feeds.yaml",
    PROJECT_ROOT / "config" / "source_registry" / "government_sources.yaml",
)

# 6대 핵심 권역 크롤링 타겟 (관영 매체 vs 망명/독립 언론 & 특화 싱크탱크) — source_registry 정렬
RSS_FEEDS = {
    "Russia": {
        "Official": [
            {
                "source_id": "ru_tass_en_rss",
                "url": "https://tass.com/rss/v2.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "TASS public RSS; Russian state media narrative layer, never ground truth."
            }
        ],
        "Independent": [
            {
                "source_id": "ru_meduza_rss",
                "url": "https://meduza.io/rss/all",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Meduza public RSS; independent Russian-language exiled media."
            },
            {
                "source_id": "ru_istories_rss",
                "url": "https://istories.media/rss/all.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "iStories public RSS; exiled investigative outlet tracking military smuggling."
            },
            {
                "source_id": "ru_insider_rss",
                "url": "https://news.google.com/rss/search?q=site:theins.ru&hl=ru&gl=RU&ceid=RU:ru",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "The Insider Russia public RSS; tracking intelligence operations & hybrid warfare."
            },
            {
                "source_id": "bellingcat_rss",
                "url": "https://www.bellingcat.com/feed/",
                "relationship_role": "other",
                "packet": "C",
                "license_access_note": "Bellingcat public RSS; open-source intelligence and investigative journalism."
            },
            {
                "source_id": "carnegie_russia_eurasia",
                "url": "https://news.google.com/rss/search?q=site:carnegieendowment.org+Russia&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Carnegie Russia Eurasia Center public RSS (Berlin); independent expert scholarship."
            },
            {
                "source_id": "isw_war_studies",
                "url": "https://news.google.com/rss/search?q=site:understandingwar.org&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "ISW Russian Campaign & Conflict Assessments via Google News targeted RSS."
            }
        ]
    },
    "China": {
        "Official": [
            {
                "source_id": "cn_people_daily_world_rss",
                "url": "http://en.people.cn/rss/World.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "People's Daily English World RSS; Chinese state media narrative layer."
            },
            {
                "source_id": "cn_people_daily_zh_politics_rss",
                "url": "http://www.people.com.cn/rss/politics.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "People's Daily Simplified Chinese Politics RSS; Chinese state media narrative layer."
            },
            {
                "source_id": "cn_people_daily_zh_world_rss",
                "url": "http://www.people.com.cn/rss/world.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "People's Daily Simplified Chinese World RSS; Chinese state media narrative layer."
            },
            {
                "source_id": "cn_chinanews_zh_rss",
                "url": "https://www.chinanews.com.cn/rss/scroll-news.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "China News Service (中新网) Simplified Chinese public RSS; Chinese state media layer."
            }
        ],
        "Independent": [
            {
                "source_id": "cn_rfa_rss",
                "url": "https://www.rfa.org/english/RSS",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Radio Free Asia public RSS; covers Xinjiang, South China Sea, and Chinese censorship."
            },
            {
                "source_id": "cn_bbc_zh_rss",
                "url": "https://feeds.bbci.co.uk/zhongwen/simp/rss.xml",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "BBC Chinese (Simplified) public RSS; independent Chinese-language reporting."
            },
            {
                "source_id": "cn_rfa_zh_rss",
                "url": "https://www.rfa.org/mandarin/RSS",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Radio Free Asia Mandarin public RSS; Chinese-language censorship, Xinjiang, and domestic signals."
            },
            {
                "source_id": "cn_dw_zh_rss",
                "url": "https://rss.dw.com/xml/rss-chi-all",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Deutsche Welle Chinese public RSS; independent European Chinese-language analysis."
            },
            {
                "source_id": "cn_cdt_zh_rss",
                "url": "https://chinadigitaltimes.net/chinese/feed",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "China Digital Times Chinese public RSS; censorship archive and civil discourse tracker."
            },
            {
                "source_id": "tw_cna_politics_zh_rss",
                "url": "https://feeds.feedburner.com/rsscna/politics",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Central News Agency (Taiwan) Traditional Chinese Politics RSS; cross-strait security and policy."
            },
            {
                "source_id": "tw_reporter_zh_rss",
                "url": "https://www.twreporter.org/a/rss2.xml",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "The Reporter (報導者) Traditional Chinese public RSS; non-profit investigative journalism in Taiwan."
            },
            {
                "source_id": "cn_gnews_semiconductor_zh_rss",
                "url": "https://news.google.com/rss/search?q=%E5%8D%8A%E5%AF%BC%E4%BD%93+OR+%E5%87%BA%E5%8F%A3%E7%AE%A1%E5%88%B6+OR+%E5%8F%B0%E6%B5%B7&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Google News Simplified Chinese targeted RSS for semiconductor, export controls, and Taiwan Strait."
            },
            {
                "source_id": "tw_gnews_strait_zh_rss",
                "url": "https://news.google.com/rss/search?q=%E5%8F%B0%E6%B5%B7+OR+%E5%8D%8A%E5%B0%8E%E9%AB%94+OR+%E4%B8%AD%E5%85%B1&hl=zh-TW&gl=TW&ceid=TW:zh-Hant",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Google News Traditional Chinese targeted RSS for Taiwan Strait, semiconductor supply chain, and CCP policy."
            },
            {
                "source_id": "csis_global",
                "url": "https://www.csis.org/rss.xml",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "CSIS public RSS; non-partisan security think tank; South China Sea & Taiwan Strait."
            },
            {
                "source_id": "aspi_strategist",
                "url": "https://www.aspistrategist.org.au/feed/",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "ASPI Strategist public RSS; Australian strategic & cyber policy analysis on China."
            }
        ]
    },
    "Middle_East": {
        "Official": [
            {
                "source_id": "ir_tehran_times_rss",
                "url": "https://www.tehrantimes.com/rss",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Tehran Times public RSS; Iranian state-aligned narrative layer."
            }
        ],
        "Independent": [
            {
                "source_id": "me_raseef22_rss",
                "url": "https://raseef22.net/feed/",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Raseef22 Arabic public RSS; independent pan-Arab media network."
            },
            {
                "source_id": "me_iranwire_rss",
                "url": "https://iranwire.com/en/feed/",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "IranWire public RSS; exiled Iranian journalists and citizen reporter network."
            },
            {
                "source_id": "me_middle_east_eye_rss",
                "url": "https://www.middleeasteye.net/rss",
                "relationship_role": "other",
                "packet": "C",
                "license_access_note": "Middle East Eye public RSS; London-based independent Middle East news outlet."
            }
        ]
    },
    "Latin_America_Mexico": {
        "Official": [],
        "Independent": [
            {
                "source_id": "mx_el_universal_rss",
                "url": "https://www.eluniversal.com.mx/arc/outboundfeeds/rss/?outputType=xml",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "El Universal public RSS; major Mexican national daily."
            },
            {
                "source_id": "mx_animal_politico_rss",
                "url": "https://news.google.com/rss/search?q=site:animalpolitico.com&hl=es-419&gl=MX&ceid=MX:es-419",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Animal Político via Google News targeted RSS; premier Mexican investigative outlet."
            },
            {
                "source_id": "wilson_center_mexico",
                "url": "https://news.google.com/rss/search?q=site:wilsoncenter.org&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Wilson Center Mexico Institute & Latin America via Google News targeted RSS."
            },
            {
                "source_id": "wola_latin_america",
                "url": "https://news.google.com/rss/search?q=site:wola.org&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "WOLA Latin America human rights, cartels, border via Google News targeted RSS."
            },
            {
                "source_id": "ar_clarin_rss",
                "url": "https://www.clarin.com/rss/lo-ultimo/",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Clarín public RSS; major Argentine daily covering Milei administration."
            },
            {
                "source_id": "ar_pagina12_rss",
                "url": "https://news.google.com/rss/search?q=site:pagina12.com.ar&hl=es-419&gl=AR&ceid=AR:es-419",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Página/12 via Google News targeted RSS; Argentine progressive daily."
            },
            {
                "source_id": "br_agencia_publica_rss",
                "url": "https://apublica.org/feed/",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Agência Pública public RSS; Brazilian non-profit investigative journalism."
            },
            {
                "source_id": "ve_armando_info_rss",
                "url": "https://armando.info/feed/",
                "relationship_role": "competitor_adversary_axis",
                "packet": "C",
                "license_access_note": "Armando.info public RSS; Venezuelan exiled investigative journalism."
            },
            {
                "source_id": "inter_american_dialogue",
                "url": "https://www.thedialogue.org/feed/",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Inter-American Dialogue public RSS; Latin America governance & lithium supply chains."
            }
        ]
    },
    "Japan_EastAsia": {
        "Official": [],
        "Independent": [
            {
                "source_id": "jp_mainichi_rss",
                "url": "https://news.google.com/rss/search?q=site:mainichi.jp&hl=ja&gl=JP&ceid=JP:ja",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Mainichi Shimbun English public RSS; Japanese daily covering LDP politics & defense."
            },
            {
                "source_id": "jp_asahi_rss",
                "url": "https://rss.asahi.com/rss/asahi/newsheadlines.rdf",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Asahi Shimbun Japanese headlines public RSS; liberal perspective on parliament."
            },
            {
                "source_id": "jp_japan_times_rss",
                "url": "https://www.japantimes.co.jp/feed/",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "The Japan Times public RSS; independent English daily covering Japanese policy."
            },
            {
                "source_id": "jp_bunshun_rss",
                "url": "https://news.google.com/rss/search?q=site:bunshun.jp&hl=ja&gl=JP&ceid=JP:ja",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Bunshun Online via Google News targeted RSS; political funding & scandal watchdog."
            },
            {
                "source_id": "tokyo_foundation",
                "url": "https://news.google.com/rss/search?q=site:tkfd.or.jp&hl=ja&gl=JP&ceid=JP:ja",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Tokyo Foundation for Policy Research via Google News targeted RSS."
            }
        ]
    },
    "Global_Trade_Investigative": {
        "Official": [],
        "Independent": [
            {
                "source_id": "global_occrp_rss",
                "url": "https://www.occrp.org/en/feed",
                "relationship_role": "other",
                "packet": "C",
                "license_access_note": "OCCRP public RSS; global reporting on organized crime, shell companies & sanctions."
            },
            {
                "source_id": "us_propublica_rss",
                "url": "https://feeds.propublica.org/propublica/main",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "ProPublica public RSS; non-profit investigative journalism."
            },
            {
                "source_id": "piie_trade_policy",
                "url": "https://news.google.com/rss/search?q=site:piie.com&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "PIIE international economics and tariff/trade policy via Google News targeted RSS."
            },
            {
                "source_id": "rusi_military",
                "url": "https://news.google.com/rss/search?q=site:rusi.org&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "RUSI defense & military analysis via Google News targeted RSS."
            },
            {
                "source_id": "al_jazeera_all",
                "url": "https://www.aljazeera.com/xml/rss/all.xml",
                "relationship_role": "other",
                "packet": "legacy",
                "license_access_note": "Public Al Jazeera RSS; Qatari state-affiliated broadcaster."
            }
        ]
    },
    "United_States_Policy_Tech": {
        "Official": [
            {
                "source_id": "us_state_dept_press",
                "url": "https://news.google.com/rss/search?q=site:state.gov+briefing+OR+statement&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "A",
                "license_access_note": "US State Department briefings and official statements."
            },
            {
                "source_id": "us_commerce_bis",
                "url": "https://news.google.com/rss/search?q=%22Bureau+of+Industry+and+Security%22+export+control+OR+%22Entity+List%22&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "A",
                "license_access_note": "US Commerce BIS export control updates on semiconductors & AI hardware."
            }
        ],
        "Independent": [
            {
                "source_id": "us_politico_congress",
                "url": "https://rss.politico.com/congress.xml",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "Politico Congress RSS; US midterm elections, legislation, CHIPS Act scrutiny."
            },
            {
                "source_id": "us_thehill_tech",
                "url": "https://thehill.com/policy/technology/feed/",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "The Hill Technology policy; tech espionage, AI regulation, and antitrust."
            },
            {
                "source_id": "us_csis_tech_semiconductors",
                "url": "https://news.google.com/rss/search?q=site:csis.org+%22semiconductor%22+OR+%22CHIPS%22+OR+%22NVIDIA%22&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "CSIS strategic technology research; export controls, NVIDIA & chip chokepoints."
            },
            {
                "source_id": "us_chips_supplychain_osint",
                "url": "https://news.google.com/rss/search?q=%22Jensen+Huang%22+OR+%22NVIDIA%22+export+control+OR+espionage&hl=en-US&gl=US&ceid=US:en",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Targeted Google News RSS on NVIDIA CEO Jensen Huang, export control compliance & security rumors."
            }
        ]
    },
    "Europe_UK": {
        "Independent": [
            {
                "source_id": "uk_bbc_world_rss",
                "url": "https://feeds.bbci.co.uk/news/world/rss.xml",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "BBC World public RSS; headline/summary metadata only."
            },
            {
                "source_id": "uk_ft_world_rss",
                "url": "https://www.ft.com/world?format=rss",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Financial Times World public RSS; headline/summary metadata only."
            },
            {
                "source_id": "fr_france24_en_rss",
                "url": "https://www.france24.com/en/rss",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "France 24 English public RSS; European perspective on global affairs."
            },
            {
                "source_id": "de_dw_world_en_rss",
                "url": "https://rss.dw.com/rdf/rss-en-world",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Deutsche Welle English World RSS; German public international broadcaster."
            },
            {
                "source_id": "eu_euronews_en_rss",
                "url": "https://www.euronews.com/rss",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Euronews English public RSS; EU policy and energy security."
            },
            {
                "source_id": "eu_politico_europe_rss",
                "url": "https://www.politico.eu/feed/",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Politico Europe public RSS; EU institutions, tariffs, and regulation."
            }
        ]
    },
    "US_Mainstream": {
        "Independent": [
            {
                "source_id": "us_nyt_world_rss",
                "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "New York Times World public RSS; headline/summary metadata only."
            },
            {
                "source_id": "us_wapo_world_rss",
                "url": "https://feeds.washingtonpost.com/rss/world",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "Washington Post World public RSS; headline/summary metadata only."
            },
            {
                "source_id": "us_wsj_world_rss",
                "url": "https://feeds.a.dj.com/rss/RSSWorldNews.xml",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "Wall Street Journal World public RSS; trade, supply chain, and markets."
            },
            {
                "source_id": "us_npr_world_rss",
                "url": "https://feeds.npr.org/1004/rss.xml",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "NPR World public RSS; US public radio international news."
            },
            {
                "source_id": "us_cnbc_world_rss",
                "url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=100727362",
                "relationship_role": "domestic_us",
                "packet": "B",
                "license_access_note": "CNBC World public RSS; market, earnings, and tariff news."
            }
        ]
    },
    "Asia_IndoPacific": {
        "Independent": [
            {
                "source_id": "hk_scmp_world_rss",
                "url": "https://www.scmp.com/rss/91/feed",
                "relationship_role": "other",
                "packet": "C",
                "license_access_note": "South China Morning Post public RSS; Hong Kong perspective on China, trade, and tech."
            },
            {
                "source_id": "jp_nikkei_asia_rss",
                "url": "https://asia.nikkei.com/rss/feed/nar",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Nikkei Asia public RSS; semiconductor and Asian supply chain coverage."
            },
            {
                "source_id": "sg_cna_asia_rss",
                "url": "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6511",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Channel NewsAsia (Singapore) public RSS; ASEAN and Malacca Strait lens."
            },
            {
                "source_id": "in_the_hindu_intl_rss",
                "url": "https://www.thehindu.com/news/international/feeder/default.rss",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "The Hindu International public RSS; Indian and South Asian geopolitics."
            },
            {
                "source_id": "au_abc_world_rss",
                "url": "https://www.abc.net.au/news/feed/45910/rss.xml",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "ABC News Australia World public RSS; AUKUS, Indo-Pacific, and critical minerals."
            },
            {
                "source_id": "kr_yonhap_en_rss",
                "url": "https://en.yna.co.kr/RSS/news.xml",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Yonhap News English public RSS; Korean peninsula diplomacy and industry."
            }
        ]
    },
    "MiddleEast_Africa_Mainstream": {
        "Independent": [
            {
                "source_id": "il_haaretz_rss",
                "url": "https://www.haaretz.com/srv/haaretz-latest-headlines",
                "relationship_role": "ally",
                "packet": "B",
                "license_access_note": "Haaretz public RSS; Israeli domestic and regional analysis."
            },
            {
                "source_id": "af_africanews_rss",
                "url": "https://www.africanews.com/feed/rss",
                "relationship_role": "other",
                "packet": "B",
                "license_access_note": "Africanews public RSS; African geopolitics, resources, and conflicts."
            }
        ]
    }
}


# clean_html defined above with fallback

_NOISE_MEDIA_URL_RE = re.compile(
    r"(/|_|-)(avatar|emoji|favicon|icon|logo|banner|pixel|spacer|sprite|badge|button)s?(/|_|-|\.)"
    r"|\b1x1\b|\.svg(\?|$)|^data:image/|giphy\.com|tenor\.com|9gag\.com"
    r"|doubleclick\.net|googlesyndication\.com|googleadservices\.com|gravatar\.com|lh3\.googleusercontent\.com/J6_coFbogxhRI9iM864NL_liGXvsQp2AupsKei7z0cNNfDvGUmWUy20nuUhkREQyrpY4bEeIBuc",
    re.IGNORECASE,
)
_IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_VID_TAG_RE = re.compile(r"<(?:video|source|iframe)\b[^>]*>", re.IGNORECASE)
_SRC_ATTR_RE = re.compile(r'\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)
_ALT_ATTR_RE = re.compile(r'\balt=["\']([^"\']+)["\']', re.IGNORECASE)
_PDF_URL_RE = re.compile(r'https?://[^\s"\'<>]+\.pdf(?:\?[^\s"\'<>]*)?', re.IGNORECASE)


def is_clean_rss_media_url(url: str) -> bool:
    u = (url or "").strip()
    if not u or len(u) < 10 or not u.startswith(("http://", "https://")):
        return False
    if _NOISE_MEDIA_URL_RE.search(u):
        return False
    return True


def extract_entry_multimodal(entry, title: str, raw_summary: str) -> dict:
    """
    0-Byte 무다운로드 원칙에 따라 RSS entry의 <media:content>, <media:thumbnail>,
    <enclosure>, 그리고 본문 HTML 내 <img>/<video>/PDF 링크와 alt_text를 추출한다.
    아바타, 로고, 1x1 트래킹 픽셀, 이모지 아이콘은 즉시 배제한다.
    """
    media_urls: list[str] = []
    video_urls: list[str] = []
    pdf_urls: list[str] = []
    alt_texts: list[str] = []

    def _register_url(u: str, m_kind: str = "image", alt: str = "") -> None:
        u_clean = (u or "").strip()
        if not is_clean_rss_media_url(u_clean):
            return
        u_lower = u_clean.lower().split("?")[0]
        if u_lower.endswith(".pdf") or m_kind == "pdf":
            if u_clean not in pdf_urls:
                pdf_urls.append(u_clean)
        elif u_lower.endswith((".mp4", ".webm", ".mov", ".m3u8")) or m_kind == "video":
            if u_clean not in video_urls:
                video_urls.append(u_clean)
        else:
            if u_clean not in media_urls:
                media_urls.append(u_clean)
        alt_clean = clean_html(alt).strip()
        if alt_clean and len(alt_clean) >= 4 and alt_clean not in alt_texts:
            alt_texts.append(alt_clean[:240])

    # 1. <media:content>
    for mc in entry.get("media_content", []) or []:
        if isinstance(mc, dict):
            m_url = mc.get("url") or ""
            m_type = str(mc.get("type") or mc.get("medium") or "").lower()
            kind = "video" if "video" in m_type else ("pdf" if "pdf" in m_type else "image")
            _register_url(m_url, kind, str(mc.get("title") or ""))

    # 2. <media:thumbnail>
    for mt in entry.get("media_thumbnail", []) or []:
        if isinstance(mt, dict):
            _register_url(mt.get("url") or "", "image", "")

    # 3. <enclosure> 및 links
    for enc in entry.get("enclosures", []) or []:
        if isinstance(enc, dict):
            e_url = enc.get("href") or enc.get("url") or ""
            e_type = str(enc.get("type") or "").lower()
            if "audio" in e_type:
                continue
            kind = "video" if "video" in e_type else ("pdf" if "pdf" in e_type else "image")
            _register_url(e_url, kind, "")

    for lnk in entry.get("links", []) or []:
        if isinstance(lnk, dict):
            l_href = str(lnk.get("href") or "").strip()
            l_rel = str(lnk.get("rel") or "").lower()
            l_type = str(lnk.get("type") or "").lower()
            if l_href.lower().split("?")[0].endswith(".pdf") or "pdf" in l_type:
                _register_url(l_href, "pdf", str(lnk.get("title") or "Official Document PDF"))
            elif l_rel == "enclosure" and "audio" not in l_type:
                kind = "video" if "video" in l_type else "image"
                _register_url(l_href, kind, str(lnk.get("title") or ""))

    # 4. Raw HTML (summary + content 블록) 스캔
    content_html = ""
    for c_item in entry.get("content", []) or []:
        if isinstance(c_item, dict):
            content_html += " " + str(c_item.get("value") or "")
    combined_html = f"{raw_summary} {content_html}"

    for img_tag in _IMG_TAG_RE.findall(combined_html):
        src_m = _SRC_ATTR_RE.search(img_tag)
        alt_m = _ALT_ATTR_RE.search(img_tag)
        if src_m:
            _register_url(src_m.group(1), "image", alt_m.group(1) if alt_m else "")

    for vid_tag in _VID_TAG_RE.findall(combined_html):
        src_m = _SRC_ATTR_RE.search(vid_tag)
        if src_m:
            _register_url(src_m.group(1), "video", "")

    for pdf_u in _PDF_URL_RE.findall(combined_html):
        _register_url(pdf_u, "pdf", "Official Document PDF")

    primary_media = media_urls[0] if media_urls else ""
    primary_video = video_urls[0] if video_urls else ""
    primary_pdf = pdf_urls[0] if pdf_urls else ""
    primary_alt = " | ".join(alt_texts)[:240]
    has_media = bool(primary_media or primary_video or primary_pdf)

    # 전처리 브릿지(bridge_preprocess_lanes.py)가 Summary 컬럼에서 멀티모달 태그를
    # 유실 없이 파싱할 수 있도록 정제된 요약문 끝에 보존용 멀티모달 태그 스니펫 부착
    preserved_tags: list[str] = []
    if primary_media:
        safe_alt = (alt_texts[0] if alt_texts else clean_html(title)[:120]).replace('"', "'")
        preserved_tags.append(f'<img src="{primary_media}" alt="{safe_alt}">')
    if primary_video:
        preserved_tags.append(f'<video src="{primary_video}"></video>')
    if primary_pdf:
        preserved_tags.append(primary_pdf)

    return {
        "media_url": primary_media,
        "video_url": primary_video,
        "pdf_url": primary_pdf,
        "alt_text": primary_alt,
        "has_media": has_media,
        "preserved_snippet": " ".join(preserved_tags),
    }


def load_registered_feeds():
    registered = {}
    for registry_path in REGISTRY_PATHS:
        with registry_path.open(encoding="utf-8") as f:
            payload = yaml.safe_load(f) or {}
        for source in payload.get("sources", []):
            if (
                source.get("collector") != "scripts/collection/fetch_signal_gap_rss.py"
                or not source.get("enabled", False)
                or source.get("access_method") != "rss"
            ):
                continue
            source_id = source["source_id"]
            region = "China" if source.get("country") in {"CN", "HK", "TW"} else "Registry_Optional"
            source_type = (
                "Official"
                if source.get("source_type") in {"official_statement", "state_media", "state_media_news"}
                else "Independent"
            )
            registered[source_id] = {
                "region": region,
                "source_type": source_type,
                "feed_meta": {
                    "source_id": source_id,
                    "url": source["url"],
                    "relationship_role": source.get("relationship_role", "other"),
                    "packet": source.get("packet", "legacy"),
                    "license_access_note": source["license_access_note"],
                },
            }
    return registered


def resolve_feeds(source_ids=None, with_source_ids=None):
    default_jobs = []
    default_ids = set()
    for region, source_types in RSS_FEEDS.items():
        for source_type, feeds in source_types.items():
            for feed_meta in feeds:
                default_jobs.append((region, source_type, feed_meta))
                if isinstance(feed_meta, dict):
                    default_ids.add(feed_meta["source_id"])

    only_ids = source_ids or []
    extra_ids = with_source_ids or []
    if not only_ids and not extra_ids:
        selected_jobs = default_jobs
    else:
        selected_jobs = [] if only_ids else list(default_jobs)
        registered = load_registered_feeds()
        defaults_by_id = {
            feed_meta["source_id"]: (region, source_type, feed_meta)
            for region, source_type, feed_meta in default_jobs
            if isinstance(feed_meta, dict)
        }
        requested_ids = only_ids or extra_ids
        unknown_ids = [
            source_id for source_id in requested_ids
            if source_id not in registered and source_id not in defaults_by_id
        ]
        if unknown_ids:
            raise ValueError(f"Unknown or disabled source_id: {', '.join(unknown_ids)}")
        selected_ids = set(default_ids) if not only_ids else set()
        for source_id in requested_ids:
            if source_id in selected_ids:
                continue
            job = registered.get(source_id) or defaults_by_id[source_id]
            if isinstance(job, tuple):
                selected_jobs.append(job)
            else:
                selected_jobs.append((job["region"], job["source_type"], job["feed_meta"]))
            selected_ids.add(source_id)

    selected_feeds = {}
    for region, source_type, feed_meta in selected_jobs:
        selected_feeds.setdefault(region, {}).setdefault(source_type, []).append(feed_meta)
    return selected_feeds


def canonicalize_url(url):
    parts = urlsplit((url or "").strip())
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, parts.query, ""))


def fetch_rss_data(source_ids=None, with_source_ids=None, limit=10, dry_run=False, output_tag=None):
    print("📡 글로벌 신호 괴리율(Signal Gap) RSS 데이터 수집 시작 (Packet C 레지스트리 연동)...")
    selected_feeds = resolve_feeds(source_ids=source_ids, with_source_ids=with_source_ids)

    if dry_run:
        planned = [
            feed_meta["source_id"]
            for source_types in selected_feeds.values()
            for feeds in source_types.values()
            for feed_meta in feeds
        ]
        print(f"DRY-RUN: {len(planned)}개 소스, 피드당 최대 {limit}건 — 네트워크·파일 쓰기 없음")
        for source_id in planned:
            print(f"  - {source_id}")
        return []

    collected_data = []
    source_receipts = []
    output_suffix = f"_{output_tag}" if output_tag else ""
    raw_ref = f"data/signal_gap/rss_signal_gap{output_suffix}_latest.csv" if output_tag else RAW_REF
    observed_at_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for region, source_types in selected_feeds.items():
        print(f"\n[{region}] 권역 수집 중...")

        for source_type, feeds in source_types.items():
            for feed_meta in feeds:
                if isinstance(feed_meta, str):
                    url = feed_meta
                    source_id = "legacy_signal_gap_feed"
                    relationship_role = "competitor_adversary_axis" if region != "Global_South" else "other"
                    packet = "C" if region != "Global_South" else "legacy"
                    license_note = "Public RSS feed."
                else:
                    url = feed_meta["url"]
                    source_id = feed_meta["source_id"]
                    relationship_role = feed_meta["relationship_role"]
                    packet = feed_meta["packet"]
                    license_note = feed_meta["license_access_note"]

                print(f"  -> {source_type} 매체 접근 중 [{source_id} / {relationship_role}]: {url}")
                try:
                    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
                    response = requests.get(url, headers=headers, timeout=10)

                    if response.status_code != 200:
                        print(f"     ⚠️ 서버 응답 에러 ({response.status_code}): {url}")
                        source_receipts.append({
                            "source_id": source_id,
                            "region": region,
                            "source_type": source_type,
                            "relationship_role": relationship_role,
                            "packet": packet,
                            "source_url": url,
                            "observed_at": observed_at_utc,
                            "http_status": response.status_code,
                            "parse_status": "BLOCKED" if response.status_code in (401, 403) else "PARSE_ERROR",
                            "items_collected": 0,
                            "license_access_note": license_note,
                        })
                        continue

                    feed = feedparser.parse(response.content)
                    entries = feed.entries[:limit]

                    if not entries:
                        print("     ⚠️ 기사가 없습니다. (RSS 형식이 아니거나 차단되었을 수 있음)")
                        source_receipts.append({
                            "source_id": source_id,
                            "region": region,
                            "source_type": source_type,
                            "relationship_role": relationship_role,
                            "packet": packet,
                            "source_url": url,
                            "observed_at": observed_at_utc,
                            "http_status": response.status_code,
                            "parse_status": "PARSE_ERROR",
                            "items_collected": 0,
                            "license_access_note": license_note,
                        })
                        continue

                    feed_media_count = 0
                    for entry in entries:
                        pub_date = entry.get('published', '')
                        link = entry.get('link', '')
                        title = entry.get('title', '')
                        raw_summary = entry.get('summary', '')
                        cleaned_summary = clean_html(raw_summary)[:500]
                        mm = extract_entry_multimodal(entry, title, raw_summary)
                        if mm["has_media"]:
                            feed_media_count += 1
                        summary_with_media = (
                            f"{cleaned_summary} {mm['preserved_snippet']}".strip()
                            if mm["preserved_snippet"]
                            else cleaned_summary
                        )
                        content_hash = hashlib.sha256(
                            f"{source_id}|{link}|{title}".encode("utf-8", errors="ignore")
                        ).hexdigest()[:16]

                        collected_data.append({
                            'Region': region,
                            'Source_Type': source_type,
                            'Source_ID': source_id,
                            'Relationship_Role': relationship_role,
                            'Packet': packet,
                            'Feed_URL': url,
                            'Title': title,
                            'Summary': summary_with_media,
                            'Link': link,
                            'Media_URL': mm["media_url"],
                            'Video_URL': mm["video_url"],
                            'PDF_URL': mm["pdf_url"],
                            'Alt_Text': mm["alt_text"],
                            'Has_Media': mm["has_media"],
                            'Published_Date': pub_date,
                            'Scraped_At': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            'Observed_At_UTC': observed_at_utc,
                            'Content_Hash': content_hash,
                            'Raw_Ref': raw_ref,
                            'Canonical_URL': canonicalize_url(link),
                            'License_Access_Note': license_note,
                        })

                    source_receipts.append({
                        "source_id": source_id,
                        "region": region,
                        "source_type": source_type,
                        "relationship_role": relationship_role,
                        "packet": packet,
                        "source_url": url,
                        "observed_at": observed_at_utc,
                        "http_status": response.status_code,
                        "parse_status": "SUCCESS",
                        "items_collected": len(entries),
                        "media_items_collected": feed_media_count,
                        "license_access_note": license_note,
                    })
                    print(f"     ✓ {len(entries)}개 기사 수집 성공 (멀티모달 첨부: {feed_media_count}건)")

                except requests.exceptions.Timeout as e:
                    print(f"     ❌ 타임아웃 ({url}): {e}")
                    source_receipts.append({
                        "source_id": source_id,
                        "region": region,
                        "source_type": source_type,
                        "relationship_role": relationship_role,
                        "packet": packet,
                        "source_url": url,
                        "observed_at": observed_at_utc,
                        "http_status": None,
                        "parse_status": "TIMEOUT",
                        "items_collected": 0,
                        "error": str(e)[:160],
                        "license_access_note": license_note,
                    })
                except Exception as e:
                    print(f"     ❌ 수집 실패 ({url}): {e}")
                    source_receipts.append({
                        "source_id": source_id,
                        "region": region,
                        "source_type": source_type,
                        "relationship_role": relationship_role,
                        "packet": packet,
                        "source_url": url,
                        "observed_at": observed_at_utc,
                        "http_status": None,
                        "parse_status": "TIMEOUT" if "timed out" in str(e).lower() else "PARSE_ERROR",
                        "items_collected": 0,
                        "error": str(e)[:160],
                        "license_access_note": license_note,
                    })

    receipt_path = DATA_DIR / f"receipt{output_suffix}_latest.json"
    receipt_payload = {
        "collector": "scripts/collection/fetch_signal_gap_rss.py",
        "observed_at": observed_at_utc,
        "packet": "C",
        "raw_ref": raw_ref,
        "selected_source_ids": source_ids or [],
        "added_source_ids": with_source_ids or [],
        "per_feed_limit": limit,
        "alert_level_set": False,
        "verification_state_set": False,
        "total_items_collected": len(collected_data),
        "sources": source_receipts,
    }
    with open(receipt_path, "w", encoding="utf-8") as f:
        json.dump(receipt_payload, f, ensure_ascii=False, indent=2)
    print(f"\n🧾 수집 영수증 저장: {receipt_path}")

    if collected_data:
        file_path = DATA_DIR / f"rss_signal_gap{output_suffix}_latest.csv"
        fieldnames = list(collected_data[0].keys())
        with open(file_path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(collected_data)
        print(f"✅ 총 {len(collected_data)}건의 기사 수집 완료! -> {file_path}")
        return collected_data
    else:
        print("\n⚠️ 수집된 데이터가 없습니다.")
        return None


def parse_args():
    parser = argparse.ArgumentParser(description="Signal Gap 공개 RSS 원시 센서 수집기")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--source-id",
        action="append",
        default=[],
        help="지정한 source_id만 수집(반복 지정 가능). 기본 소스와 registry 선택 소스 모두 지원",
    )
    selection.add_argument(
        "--with-source-id",
        action="append",
        default=[],
        help="기본 수집 목록에 registry 선택 source_id를 추가(반복 지정 가능)",
    )
    parser.add_argument("--limit", type=int, default=10, help="피드당 최대 기사 수(기본 10)")
    parser.add_argument("--dry-run", action="store_true", help="수집 계획만 출력하고 네트워크·파일 쓰기를 하지 않음")
    parser.add_argument("--output-tag", default="", help="선택 수집 산출물 구분자(영문 소문자·숫자·밑줄만)")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be >= 1")
    if args.output_tag and not re.fullmatch(r"[a-z0-9_]+", args.output_tag):
        parser.error("--output-tag must match [a-z0-9_]+")
    return args


if __name__ == "__main__":
    cli_args = parse_args()
    try:
        fetch_rss_data(
            source_ids=cli_args.source_id,
            with_source_ids=cli_args.with_source_id,
            limit=cli_args.limit,
            dry_run=cli_args.dry_run,
            output_tag=cli_args.output_tag or None,
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
