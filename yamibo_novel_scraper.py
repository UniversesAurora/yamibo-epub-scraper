#!/usr/bin/env python3
"""
Yamibo 小说爬虫
"""
import argparse
import hashlib
import os
import re
import requests
import sys
from bs4 import BeautifulSoup, NavigableString
from ebooklib import epub
import time
from urllib.parse import urljoin


class YamiboScraper:
    def __init__(self, username, password, save_html, tid):
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        self.base_url = 'https://bbs.yamibo.com'
        self.images = {}  # {url: (filename, binary_data)}
        self.thread_title = ''
        self.op_id = ''
        self.op_name = ''
        self.tid = tid
        self.start_page = 1
        self.save_html = save_html
        # HTML 保存到脚本所在目录的 ./html/ 下
        script_path = os.path.dirname(os.path.abspath(sys.argv[0]))
        self.html_dir = os.path.join(script_path, 'html')
        if save_html:
            os.makedirs(self.html_dir, exist_ok=True)

    def _calculate_aliyun_waf_cookie(self, arg1):
        """破解阿里云 WAF 的 acw_sc__v2 生成算法"""
        m = [15, 35, 29, 24, 33, 16, 1, 38, 10, 9, 19, 31, 40, 27, 22, 23, 25, 13, 6, 11, 39, 18, 20, 8, 14, 21, 32, 26, 2, 30, 7, 4, 17, 5, 3, 28, 34, 37, 12, 36]
        
        q = [''] * 40
        for i in range(min(len(arg1), 40)):
            for j in range(40):
                if m[j] == i + 1:
                    q[j] = arg1[i]
        
        u = "".join(q)
        p = "3000176000856006061501533003690027800375"
        
        v = ""
        for i in range(0, min(len(u), len(p)), 2):
            hex_u = int(u[i:i+2], 16)
            hex_p = int(p[i:i+2], 16)
            xor_val = hex_u ^ hex_p
            hex_str = hex(xor_val)[2:]
            if len(hex_str) == 1:
                hex_str = '0' + hex_str
            v += hex_str
            
        return v

    def _fetch_page(self, url):
        """获取页面HTML，遇到WAF拦截自动破解。返回HTML字符串"""
        response = self.session.get(url)
        html = response.text

        # ================= 阿里云 WAF 拦截处理 =================
        if 'arg1=' in html and 'acw_sc__v2' in html:
            # 保存拦截页
            self._save_debug_html("waf_block.html", html)

            match = re.search(r"var\s+arg1\s*=\s*'([A-Z0-9]+)'", html)
            if match:
                print("  [!] 触发反爬虫安全验证，正在自动计算 Cookie...")
                arg1 = match.group(1)
                acw_sc_v2 = self._calculate_aliyun_waf_cookie(arg1)

                # 设置域名为 bbs.yamibo.com 确保 Cookie 生效
                self.session.cookies.set('acw_sc__v2', acw_sc_v2, domain='bbs.yamibo.com')

                response = self.session.get(url)
                html = response.text
                print("  [✓] 验证通过！")
        # =============================================================

        return html

    def _save_debug_html(self, filename, html_content):
        """辅助方法：将指定的HTML内容保存到目录中"""
        if not self.save_html:
            return
        filepath = os.path.join(self.html_dir, f"{self.tid}_{filename}")
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html_content)

    def login(self):
            """登录yamibo论坛，包含WAF预处理和结果验证"""
            print("正在初始化网络连接并获取 WAF 通行证...")
            
            # 1. 先访问一次带随机时间戳的首页，强制不走缓存，主动触发并解决 WAF 拦截
            # 这一步执行完后，self.session 里就会带上合法的 acw_sc__v2 Cookie 了
            waf_html = self._fetch_page(f"{self.base_url}/forum.php?_t={int(time.time())}")
            self._save_debug_html("waf_check.html", waf_html)

            print("正在登录论坛...")
            login_page = self.session.get(f'{self.base_url}/member.php?mod=logging&action=login')
            self._save_debug_html("login_form.html", login_page.text)
            soup = BeautifulSoup(login_page.text, 'lxml')

            formhash = soup.find('input', {'name': 'formhash'})
            formhash_value = formhash['value'] if formhash else ''

            if not formhash_value:
                print("  [✗] 警告：无法获取 formhash，页面结构可能改变或拦截仍在继续。")

            login_data = {
                'formhash': formhash_value,
                'referer': self.base_url,
                'loginfield': 'username',
                'username': self.username,
                'password': self.password,
                'questionid': 0,
                'answer': '',
                'loginsubmit': 'true'
            }

            # 发送登录请求
            response = self.session.post(
                f'{self.base_url}/member.php?mod=logging&action=login&loginsubmit=yes&infloat=yes&lssubmit=yes&inajax=1',
                data=login_data
            )
            self._save_debug_html("login_result.html", response.text)

            time.sleep(2)

            # 2. 严格验证是否登录成功
            # Yamibo 登录成功后，返回的 XML/HTML 中通常包含用户名或 "succeed" 字样
            if self.username in response.text or "succeed" in response.text or "欢迎您回来" in response.text:
                print(f"  [✓] 登录成功！欢迎, {self.username}")
                return True
            else:
                print("  [✗] 登录失败！请检查账号密码。论坛返回的信息：")
                # 把 HTML 里的纯文本错误信息提取出来打印，方便排错
                error_soup = BeautifulSoup(response.text, 'lxml')
                print(f"      {error_soup.get_text()[:100].strip()}")
                return False

    def _make_page_url(self, base_url, page_num):
        """生成指定页码的URL，兼容两种格式"""
        # 格式1: /thread-{tid}-{page}-{n}.html
        if re.search(r'thread-\d+-\d+-\d+\.html', base_url):
            return re.sub(r'(/thread-\d+)-\d+(-\d+\.html)', rf'\1-{page_num}\2', base_url)
        # 格式2: forum.php?...&page=n&...
        cleaned = re.sub(r'([?&])page=\d+&?', lambda m: m.group(1) if m.group(0).endswith('&') else '', base_url)
        cleaned = cleaned.rstrip('?&')
        sep = '&' if '?' in cleaned else '?'
        return f"{cleaned}{sep}page={page_num}"

    def get_thread_pages(self, thread_url, pre_author_id=None):
        """获取从当前页开始的所有页面URL，同时准确定位帖子标题和楼主信息"""
        print(f"正在分析帖子: {thread_url}")
        thread_html = self._fetch_page(thread_url)
        soup = BeautifulSoup(thread_html, 'lxml')

        # 1. 提取帖子标题
        title_tag = soup.find('title')
        raw_title = title_tag.get_text().strip() if title_tag else ''
        self.thread_title = raw_title.split('-')[0].strip() if '-' in raw_title else raw_title

        # 2. 判断当前你输入的是第几页（从URL中提取）
        m = re.search(r'thread-\d+-(\d+)-\d+\.html', thread_url)
        if m:
            start_page = int(m.group(1))
        else:
            m = re.search(r'[?&]page=(\d+)', thread_url)
            start_page = int(m.group(1)) if m else 1

        self.op_id, self.op_name = '', ''
        self.start_page = start_page

        # 3. 核心优化：如果已经明确了 author_id，直接用！不用再去查了。
        if pre_author_id:
            self.op_id = pre_author_id
            print(f"  [ℹ] 已从 URL 或参数中获取到指定作者 ID ({self.op_id})，跳过楼主身份抓取。")
            # 既然是只看该作者的页面，当前页肯定有他的回帖，顺手把作者名字捞出来
            author_link = soup.find('a', href=re.compile(rf'uid[=-]{self.op_id}'))
            if author_link:
                self.op_name = author_link.get_text().strip()
                
        # 4. 如果没有明确作者，再去乖乖找楼主
        else:
            if start_page == 1:
                first_post = soup.find('div', id=re.compile(r'^post_\d+'))
                if first_post:
                    author_link = first_post.find('a', href=re.compile(r'uid[=-]\d+'))
                    if author_link:
                        uid_match = re.search(r'uid[=-](\d+)', author_link.get('href', ''))
                        if uid_match:
                            self.op_id = uid_match.group(1)
                        self.op_name = author_link.get_text().strip()
            else:
                print("  [ℹ] 当前不是第一页，正在请求第 1 页以获取真正的楼主 ID...")
                page1_url = self._make_page_url(thread_url, 1)
                page1_html = self._fetch_page(page1_url)
                self._save_debug_html("page_1.html", page1_html)
                s1 = BeautifulSoup(page1_html, 'lxml')
                first_post = s1.find('div', id=re.compile(r'^post_\d+'))
                if first_post:
                    author_link = first_post.find('a', href=re.compile(r'uid[=-]\d+'))
                    if author_link:
                        uid_match = re.search(r'uid[=-](\d+)', author_link.get('href', ''))
                        if uid_match:
                            self.op_id = uid_match.group(1)
                        self.op_name = author_link.get_text().strip()

        pages = [thread_url]

        # 5. 检测最大页码
        max_page = start_page
        pagination = soup.find('div', class_='pg')
        if pagination:
            last_link = pagination.find('a', class_='last')
            if last_link:
                href = last_link.get('href', '')
                pm = re.search(r'thread-\d+-(\d+)-\d+\.html', href) or re.search(r'page=(\d+)', href)
                if pm:
                    max_page = int(pm.group(1))
            if max_page == start_page:
                for a in pagination.find_all('a'):
                    href = a.get('href', '')
                    pm = re.search(r'thread-\d+-(\d+)-\d+\.html', href) or re.search(r'page=(\d+)', href)
                    if pm:
                        max_page = max(max_page, int(pm.group(1)))

        if max_page > start_page:
            print(f"共 {max_page} 页内容，从第 {start_page} 页开始抓取")
        else:
            print(f"共 {max_page} 页内容")

        for page_num in range(start_page + 1, max_page + 1):
            pages.append(self._make_page_url(thread_url, page_num))

        return pages, thread_html

    def download_image(self, img_url):
        """下载图片到本地"""
        if img_url in self.images:
            return self.images[img_url]

        try:
            # 补全URL
            if img_url.startswith('//'):
                img_url = 'https:' + img_url
            elif img_url.startswith('/'):
                img_url = self.base_url + img_url
            elif img_url.startswith('data/') or img_url.startswith('attachment/'):
                # 相对路径的附件
                img_url = self.base_url + '/' + img_url
            elif not img_url.startswith('http'):
                # 其他相对路径也补全
                img_url = self.base_url + '/' + img_url

            response = self.session.get(img_url, timeout=10)
            if response.status_code == 200:
                # 生成文件名
                img_hash = hashlib.md5(img_url.encode()).hexdigest()[:10]
                ext = img_url.split('.')[-1].split('?')[0].lower()[:4]
                if ext not in ['jpg', 'jpeg', 'png', 'gif', 'webp']:
                    ext = 'jpg'
                filename = f"img_{img_hash}.{ext}"

                self.images[img_url] = (filename, response.content)
                print(f"  ✓ 下载图片: {filename}")
                return filename, response.content
        except Exception as e:
            print(f"  ✗ 下载失败: {img_url[:60]}... ({str(e)[:30]})")
            pass

        return None, None

    def chinese_to_arabic(self, chinese_num):
        """中文数字转阿拉伯数字"""
        if chinese_num.isdigit():
            return int(chinese_num)

        chinese_map = {
            '零': 0, '一': 1, '二': 2, '三': 3, '四': 4,
            '五': 5, '六': 6, '七': 7, '八': 8, '九': 9,
            '十': 10, '百': 100
        }

        result = 0
        temp = 0

        for char in chinese_num:
            if char in chinese_map:
                num = chinese_map[char]
                if num >= 10:
                    if temp == 0:
                        temp = 1
                    result += temp * num
                    temp = 0
                else:
                    temp = num

        result += temp
        return result if result > 0 else 1

    def detect_chapter_from_html(self, content_div):
        """
        从HTML中检测章节，避免识别超链接文本
        返回: (chapter_num, chapter_title)
        """
        # 获取前4行的纯文本，同时记录是否在超链接中
        # 按视觉行提取：内联元素（font/span/a/strong等）与相邻文本拼为同一行，
        # 只在<br>或块级元素（div/p）处换行
        lines_info = []  # [(text, is_in_link), ...]

        def collect_inline(elem, in_link=False):
            """递归收集内联元素的纯文本，返回(text, has_link)"""
            parts = []
            has_link = in_link
            for child in elem.children:
                if isinstance(child, NavigableString):
                    parts.append(str(child).replace('\xa0', ' '))
                elif child.name == 'a':
                    inner, _ = collect_inline(child, True)
                    parts.append(inner)
                    has_link = True
                elif child.name in ['font', 'span', 'strong', 'b', 'em', 'i']:
                    inner, child_has_link = collect_inline(child, in_link)
                    parts.append(inner)
                    if child_has_link:
                        has_link = True
                # br和块元素在内联收集时忽略
            return ''.join(parts), has_link

        def flush(buf_parts, is_link):
            """将缓冲区内容作为一行写入lines_info"""
            if len(lines_info) >= 4:
                return
            text = ''.join(buf_parts).strip()
            if text:
                lines_info.append((text, is_link))

        def process_block(elem, in_link=False):
            """按块处理：内联内容累积到缓冲区，遇<br>或块元素时换行"""
            if len(lines_info) >= 4:
                return
            buf = []
            buf_is_link = in_link
            for child in elem.children:
                if len(lines_info) >= 4:
                    break
                if isinstance(child, NavigableString):
                    buf.append(str(child).replace('\xa0', ' '))
                elif child.name == 'br':
                    flush(buf, buf_is_link)
                    buf = []
                    buf_is_link = in_link
                elif child.name in ['font', 'span', 'strong', 'b', 'em', 'i']:
                    text, child_has_link = collect_inline(child, in_link)
                    buf.append(text)
                    if child_has_link:
                        buf_is_link = True
                elif child.name == 'a':
                    text, _ = collect_inline(child, True)
                    buf.append(text)
                    buf_is_link = True
                elif child.name in ['div', 'p']:
                    flush(buf, buf_is_link)
                    buf = []
                    buf_is_link = in_link
                    if len(lines_info) < 4:
                        process_block(child, in_link)
                else:
                    flush(buf, buf_is_link)
                    buf = []
                    buf_is_link = in_link
                    if len(lines_info) < 4:
                        process_block(child, in_link)
            flush(buf, buf_is_link)

        process_block(content_div)

        # 章节匹配模式（关键字前必须是开头或空白，数字后必须是空白或结尾）
        patterns = [
            r'(?:^|\s)Episode\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)episode\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)EPISODE\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)pisode\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)Pisode\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)第([零一二三四五六七八九十百\d]+)章(?:\s+(.*))?$',
            r'(?:^|\s)第([零一二三四五六七八九十百\d]+)话(?:\s+(.*))?$',
            r'(?:^|\s)Chapter\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)chapter\s*(\d+)(?:\s+(.*))?$',
            r'(?:^|\s)【第([零一二三四五六七八九十百\d]+)章】(?:\s+(.*))?$',
            r'(?:^|\s)\[第([零一二三四五六七八九十百\d]+)章\](?:\s+(.*))?$',
        ]

        # 检测前4行
        for i, (line, is_in_link) in enumerate(lines_info):
            if is_in_link:  # 超链接中的文本不识别
                continue

            if len(line) > 100:  # 太长的行跳过
                continue

            for pattern in patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    chapter_num_str = match.group(1)
                    # group(2)可能是None，需要处理
                    chapter_title = (match.group(2) or '').strip() if len(match.groups()) > 1 else ''

                    chapter_num = self.chinese_to_arabic(chapter_num_str)

                    # 如果有标题，直接返回
                    if chapter_title:
                        return chapter_num, f"第 {chapter_num} 章 {chapter_title}"

                    # 没有标题，检查前一行
                    if i > 0:
                        prev_line, prev_is_link = lines_info[i - 1]
                        # 前一行不是超链接、不是分隔符、长度合适
                        if prev_line and not prev_is_link and len(prev_line) < 50:
                            # 检查不是分隔符
                            if not re.match(r'^[-─=_]{3,}$', prev_line):
                                return chapter_num, f"第 {chapter_num} 章 {prev_line}"

                    return chapter_num, f"第 {chapter_num} 章"

        return None, None

    def scrape_post_content(self, thread_url, author_id=None):
        """爬取所有帖子。author_id 为 None 时自动使用楼主ID"""
        pages, thread_html = self.get_thread_pages(thread_url, pre_author_id=author_id)

        if author_id is None:
            author_id = self.op_id
        if not author_id:
            print("无法确定作者ID，请通过 -a 手动指定")
            return []

        all_posts = []

        for relative_page_num, page_url in enumerate(pages, start=1):
            # 计算实际页码：相对页号 + start_page - 1
            actual_page_num = relative_page_num + self.start_page - 1
            print(f"正在爬取第 {relative_page_num}/{len(pages)} ({actual_page_num})...")
            time.sleep(1)

            # 第一页直接使用之前抓取的 thread_html
            if relative_page_num == 1:
                page_html = thread_html
            else:
                page_html = self._fetch_page(page_url)
            self._save_debug_html(f"page_{actual_page_num}.html", page_html)
            soup = BeautifulSoup(page_html, 'lxml')

            posts = soup.find_all('div', id=re.compile(r'^post_\d+'))

            for post in posts:
                author_link = post.find('a', href=re.compile(rf'uid[=-]{author_id}'))
                if not author_link:
                    continue

                content_div = post.find('td', class_='t_f')
                if content_div:
                    # 移除编辑信息
                    for tag in content_div.find_all('i', class_='pstatus'):
                        tag.decompose()

                    # 移除引用
                    for tag in content_div.find_all('blockquote'):
                        tag.decompose()

                    # 移除附件信息
                    for tag in content_div.find_all(['div', 'dl', 'dd', 'span', 'p'],
                                                     class_=re.compile(r'(attach|tip|imgalt|attnm|imgtitle)')):
                        tag.decompose()

                    # 移除包含附件关键字的小段落
                    for tag in list(content_div.find_all(['div', 'p', 'span', 'font'])):
                        text = tag.get_text()
                        if len(text) < 200 and any(kw in text for kw in
                            ['下载附件', '保存到相册', '上传', 'KB', 'MB', '下载次数', '点击文件名下载']):
                            tag.decompose()

                    for tag in content_div.find_all(['script', 'style']):
                        tag.decompose()

                    # 处理图片 - 只下载真实图片（包含attachment）
                    # 优先使用file/zoomfile属性，src可能是懒加载占位符
                    for img in content_div.find_all('img'):
                        img_url = img.get('file') or img.get('zoomfile') or img.get('src') or ''
                        if img_url and 'attachment' in img_url:
                            filename, img_data = self.download_image(img_url)
                            if filename and img_data:
                                img['src'] = f"images/{filename}"
                                img['data-local'] = 'true'
                            else:
                                img.decompose()
                        else:
                            # 表情包或占位符，删除
                            img.decompose()

                    all_posts.append(content_div)

        print(f"✓ 共爬取到 {len(all_posts)} 个帖子")
        if self.images:
            print(f"✓ 下载了 {len(self.images)} 张图片到本地")
        return all_posts

    def organize_chapters(self, post_list):
        """
        组织章节
        重复章节号直接保留，不合并不重命名
        返回: [(章节号, 章节标题, [帖子HTML列表]), ...]
        """
        organized_chapters = []
        current_chapter_num = 0
        current_chapter_title = "前言"
        current_posts = []

        print("\n正在分析章节结构...")

        for post_idx, content_div in enumerate(post_list, 1):
            chapter_num, chapter_title = self.detect_chapter_from_html(content_div)

            if chapter_num:
                # 识别到章节号，开始新章节
                # 保存之前的章节
                if current_posts:
                    organized_chapters.append((current_chapter_num, current_chapter_title, current_posts))
                    print(f"  ✓ {current_chapter_title}")

                # 开始新章节（即使章节号重复也创建新章节）
                current_chapter_num = chapter_num
                current_chapter_title = chapter_title
                current_posts = [content_div]
            else:
                # 没识别到章节号，合并到前一章
                current_posts.append(content_div)

        # 保存最后一章
        if current_posts:
            organized_chapters.append((current_chapter_num, current_chapter_title, current_posts))
            print(f"  ✓ {current_chapter_title}")

        print(f"\n✓ 共识别出 {len(organized_chapters)} 个章节")

        # 统计重复章节
        chapter_nums = [ch[0] for ch in organized_chapters]
        duplicates = [num for num in set(chapter_nums) if chapter_nums.count(num) > 1]
        if duplicates:
            print(f"  ℹ 发现 {len(duplicates)} 个重复的章节号: {sorted(duplicates)}")
            print(f"  ℹ 重复章节已按顺序保留（不合并）")

        return organized_chapters

    def html_to_epub_content(self, html_list):
        """将HTML列表转换为EPUB内容，保留格式"""
        parts = []

        for idx, html_elem in enumerate(html_list):
            if idx > 0:
                # 帖子分隔符（前后留空行）
                parts.append('<br/><br/><div class="separator">──────────────────────────────</div><br/><br/>')

            content = self.process_html(html_elem)
            parts.append(content)

        return '\n'.join(parts)

    def process_html(self, element):
        """递归处理HTML，保留格式"""
        result = []

        for child in element.children:
            if isinstance(child, NavigableString):
                text = str(child).strip()
                if text:
                    # 不是在特殊标签内的文本，包装成段落
                    result.append(text)
            elif child.name == 'br':
                result.append('<br/>')
            elif child.name == 'img':
                src = child.get('src', '')
                if src and child.get('data-local'):  # 只显示成功下载的图片
                    result.append(f'<br/><div class="img-container"><img src="{src}" alt=""/></div><br/>')
            elif child.name in ['strong', 'b']:
                inner = self.process_html(child)
                if inner:
                    result.append(f'<strong>{inner}</strong>')
            elif child.name in ['em', 'i']:
                inner = self.process_html(child)
                if inner:
                    result.append(f'<em>{inner}</em>')
            elif child.name == 'a':
                href = child.get('href', '')
                if href:
                    if href.startswith('/'):
                        href = self.base_url + href
                    inner = self.process_html(child)
                    if inner:
                        result.append(f'<a href="{href}">{inner}</a>')
            elif child.name in ['p', 'div']:
                inner = self.process_html(child)
                if inner.strip():
                    result.append(f'<p>{inner}</p>')
            elif child.name in ['font', 'span']:
                result.append(self.process_html(child))
            else:
                result.append(self.process_html(child))

        return ''.join(result)

    def create_epub(self, post_list, title, author, output_file):
        """创建EPUB文件"""
        print(f"\n正在生成EPUB: {output_file}")

        organized_chapters = self.organize_chapters(post_list)

        book = epub.EpubBook()
        book.set_identifier(f'yamibo_{title}')
        book.set_title(title)
        book.set_language('zh')
        book.add_author(author)

        # 添加本地下载的图片到EPUB
        print(f"正在将 {len(self.images)} 张图片嵌入EPUB...")
        for img_url, (filename, img_data) in self.images.items():
            img_item = epub.EpubItem(
                uid=filename.replace('.', '_').replace('-', '_'),
                file_name=f"images/{filename}",
                media_type=self.get_image_media_type(filename),
                content=img_data
            )
            book.add_item(img_item)

        # 创建章节
        epub_chapters = []
        for idx, (chapter_num, chapter_title, html_list) in enumerate(organized_chapters):
            # 使用序号作为文件名，保持顺序
            file_name = f'chapter_{idx:04d}.xhtml'

            chapter = epub.EpubHtml(
                title=chapter_title,
                file_name=file_name,
                lang='zh'
            )

            # 转换HTML内容
            content = self.html_to_epub_content(html_list)
            chapter.content = f'<h2>{chapter_title}</h2>\n{content}'

            book.add_item(chapter)
            epub_chapters.append(chapter)

        book.toc = tuple(epub_chapters)
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())

        # CSS样式
        style = '''
        body {
            font-family: "Microsoft YaHei", "Noto Sans CJK SC", Arial, sans-serif;
            line-height: 1.8;
            margin: 1em;
        }
        h2 {
            text-align: center;
            margin: 2em 0 1.5em 0;
            font-size: 1.5em;
            color: #333;
            font-weight: bold;
        }
        p {
            margin: 0.8em 0;
            text-indent: 0;
        }
        .separator {
            text-align: center;
            color: #999;
            margin: 2em 0;
            letter-spacing: 0.2em;
            font-size: 0.9em;
        }
        .img-container {
            text-align: center;
            margin: 1.5em 0;
        }
        img {
            max-width: 100%;
            height: auto;
            display: inline-block;
        }
        strong, b {
            font-weight: bold;
        }
        em, i {
            font-style: italic;
        }
        a {
            color: #0066cc;
            text-decoration: underline;
        }
        br {
            display: block;
            margin: 0.3em 0;
            content: " ";
        }
        '''
        nav_css = epub.EpubItem(
            uid="style_nav",
            file_name="style/nav.css",
            media_type="text/css",
            content=style
        )
        book.add_item(nav_css)

        book.spine = ['nav'] + epub_chapters

        epub.write_epub(output_file, book)
        print(f"\n✓ EPUB已生成: {output_file}")

    def get_image_media_type(self, filename):
        """获取图片MIME类型"""
        ext = filename.split('.')[-1].lower()
        types = {
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg',
            'png': 'image/png',
            'gif': 'image/gif',
            'webp': 'image/webp'
        }
        return types.get(ext, 'image/jpeg')


def main():
    parser = argparse.ArgumentParser(description='Yamibo论坛小说爬虫，生成EPUB')
    parser.add_argument('url', help='帖子URL')
    parser.add_argument('-u', '--username', required=True, help='论坛用户名')
    parser.add_argument('-p', '--password', required=True, help='论坛密码')
    parser.add_argument('-a', '--author-id', default=None, help='作者用户ID（默认：楼主ID）')
    parser.add_argument('-o', '--output', help='输出EPUB路径（默认：yamibo_thread_<tid>_<帖子名>.epub）')
    parser.add_argument('-t', '--title', help='EPUB书名（默认：帖子标题）')
    parser.add_argument('-A', '--author', help='EPUB作者字段（默认：楼主用户名）')
    parser.add_argument('--save-html', action='store_true', help='保存HTML到./html/目录（用于调试）')
    args = parser.parse_args()

    # 先解析 tid，用于初始化爬虫
    tid_match = re.search(r'tid=(\d+)', args.url) or re.search(r'/thread-(\d+)-', args.url)
    tid = tid_match.group(1) if tid_match else 'unknown'

    scraper = YamiboScraper(args.username, args.password, save_html=args.save_html, tid=tid)
    scraper.login()

    # author_id 优先级：-a 选项 > URL 中的 authorid= > 楼主 ID（None 时在 scrape 内自动解析）
    url_author_id = re.search(r'authorid=(\d+)', args.url)
    pre_author_id = args.author_id or (url_author_id.group(1) if url_author_id else None)

    posts = scraper.scrape_post_content(args.url, pre_author_id)
    # get_thread_pages 已在 scrape 内运行，thread_title/op_id/op_name 已填充

    thread_title = scraper.thread_title or ''
    op_name = scraper.op_name or ''

    # 用于文件名的安全标题（去除特殊字符）
    safe_title = re.sub(r'[\\/*?:"<>|]', '', thread_title).strip() if thread_title else tid
    default_name = f"yamibo_thread_{tid}_P{scraper.start_page}_{safe_title}"

    title = args.title or thread_title or default_name
    output_file = args.output or f"{default_name}.epub"
    epub_author = args.author or op_name or 'yamibo用户'

    if not posts:
        print("未能爬取到任何内容")
        return

    scraper.create_epub(
        post_list=posts,
        title=title,
        author=epub_author,
        output_file=output_file
    )

    print(f"\n完成！EPUB文件已保存到: {output_file}")
    print(f"   共 {len(posts)} 个帖子")
    print(f"   含 {len(scraper.images)} 张图片")


if __name__ == '__main__':
    main()
