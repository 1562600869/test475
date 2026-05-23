#!/usr/bin/env python3
import argparse
import sqlite3
import sys
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'books.db')
STATUS_CHOICES = ['want', 'reading', 'done']


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def migrate_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(books)")
    columns = [col[1] for col in cursor.fetchall()]
    if 'start_date' in columns and 'started_date' not in columns:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS books_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                isbn TEXT,
                status TEXT NOT NULL DEFAULT 'want',
                started_date TEXT,
                finished_date TEXT,
                rating INTEGER,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        ''')
        cursor.execute('''
            INSERT INTO books_new (id, title, author, isbn, status, started_date, finished_date, rating, created_at, updated_at)
            SELECT id, title, author, isbn, status, start_date, end_date, rating, created_at, updated_at FROM books
        ''')
        cursor.execute('DROP TABLE books')
        cursor.execute('ALTER TABLE books_new RENAME TO books')
        conn.commit()
    conn.close()


def init_db():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            isbn TEXT,
            status TEXT NOT NULL DEFAULT 'want',
            started_date TEXT,
            finished_date TEXT,
            rating INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (book_id) REFERENCES books(id)
        )
    ''')
    conn.commit()
    conn.close()


def add_book(args):
    if args.status not in STATUS_CHOICES:
        print(f"Error: status must be one of {STATUS_CHOICES}")
        sys.exit(1)

    now = datetime.now().isoformat()
    started_date = now if args.status == 'reading' else None
    finished_date = None
    rating = None

    if args.status == 'done':
        finished_date = now
        if args.rating:
            if args.rating < 1 or args.rating > 5:
                print("Error: rating must be between 1 and 5")
                sys.exit(1)
            rating = args.rating

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO books (title, author, isbn, status, started_date, finished_date, rating, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (args.title, args.author, args.isbn, args.status, started_date, finished_date, rating, now, now))
    book_id = cursor.lastrowid
    conn.commit()
    conn.close()
    print(f"Added book: [{book_id}] {args.title} by {args.author}")


def update_status(args):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute('SELECT * FROM books WHERE id = ?', (args.book_id,))
    book = cursor.fetchone()
    if not book:
        print(f"Error: book with id {args.book_id} not found")
        sys.exit(1)

    if args.new_status not in STATUS_CHOICES:
        print(f"Error: status must be one of {STATUS_CHOICES}")
        sys.exit(1)

    now = datetime.now().isoformat()
    updates = {'status': args.new_status, 'updated_at': now}
    started_date = book['started_date']
    finished_date = book['finished_date']
    rating = book['rating']

    if args.new_status == 'reading' and not started_date:
        started_date = now
        updates['started_date'] = started_date

    if args.new_status == 'done':
        finished_date = now
        updates['finished_date'] = finished_date

        if args.rating is not None:
            if args.rating < 1 or args.rating > 5:
                print("Error: rating must be between 1 and 5")
                sys.exit(1)
            rating = args.rating
            updates['rating'] = rating
        elif rating is None:
            while True:
                try:
                    rating_input = input("Enter rating (1-5): ")
                    rating = int(rating_input)
                    if 1 <= rating <= 5:
                        break
                    print("Rating must be between 1 and 5")
                except ValueError:
                    print("Please enter a valid number")
            updates['rating'] = rating

    set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
    values = list(updates.values()) + [args.book_id]
    cursor.execute(f'UPDATE books SET {set_clause} WHERE id = ?', values)
    conn.commit()
    conn.close()
    print(f"Updated book [{args.book_id}] status to {args.new_status}")


def add_review(args):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM books WHERE id = ?', (args.book_id,))
    book = cursor.fetchone()
    if not book:
        print(f"Error: book with id {args.book_id} not found")
        sys.exit(1)

    now = datetime.now().isoformat()
    cursor.execute('''
        INSERT INTO reviews (book_id, content, created_at)
        VALUES (?, ?, ?)
    ''', (args.book_id, args.content, now))
    conn.commit()
    conn.close()
    print(f"Added review for book [{args.book_id}]")


def list_books(args):
    conn = get_db()
    cursor = conn.cursor()

    query = 'SELECT * FROM books'
    params = []

    if args.status:
        if args.status not in STATUS_CHOICES:
            print(f"Error: status must be one of {STATUS_CHOICES}")
            sys.exit(1)
        query += ' WHERE status = ?'
        params.append(args.status)

    order_map = {
        'rating': 'rating DESC',
        'end_date': 'finished_date DESC',
        'created': 'created_at DESC'
    }
    order = order_map.get(args.sort_by, 'created_at DESC')
    query += f' ORDER BY {order}'

    cursor.execute(query, params)
    books = cursor.fetchall()

    if not books:
        print("No books found")
        return

    for book in books:
        status_display = {
            'want': '[想读]',
            'reading': '[在读]',
            'done': '[已读]'
        }.get(book['status'], book['status'])

        rating_str = f" ★{book['rating']}" if book['rating'] else ''
        end_date_str = f" 完成: {book['finished_date'][:10]}" if book['finished_date'] else ''
        isbn_str = f" ISBN: {book['isbn']}" if book['isbn'] else ''

        print(f"[{book['id']}] {status_display} {book['title']} - {book['author']}{rating_str}{end_date_str}{isbn_str}")

        if args.with_reviews:
            cursor.execute('SELECT * FROM reviews WHERE book_id = ? ORDER BY created_at', (book['id'],))
            reviews = cursor.fetchall()
            for review in reviews:
                print(f"    评论 [{review['created_at'][:10]}]: {review['content']}")

    conn.close()


def show_stats(args):
    conn = get_db()
    cursor = conn.cursor()
    current_year = datetime.now().year

    cursor.execute('''
        SELECT * FROM books 
        WHERE status = 'done' AND finished_date IS NOT NULL
    ''')
    done_books = cursor.fetchall()

    this_year_books = [
        b for b in done_books
        if b['finished_date'] and datetime.fromisoformat(b['finished_date']).year == current_year
    ]

    print(f"===== 统计报告 ({current_year}年) =====")
    print(f"今年读完: {len(this_year_books)} 本")

    rated_books = [b for b in this_year_books if b['rating']]
    if rated_books:
        avg_rating = sum(b['rating'] for b in rated_books) / len(rated_books)
        print(f"平均评分: {avg_rating:.1f}")
    else:
        print("平均评分: 暂无")

    books_with_days = []
    for b in this_year_books:
        if b['started_date'] and b['finished_date']:
            start = datetime.fromisoformat(b['started_date'])
            end = datetime.fromisoformat(b['finished_date'])
            days = (end - start).days
            if days >= 0:
                books_with_days.append((b, days))

    if books_with_days:
        fastest = min(books_with_days, key=lambda x: x[1])
        slowest = max(books_with_days, key=lambda x: x[1])
        print(f"读得最快: {fastest[0]['title']} ({fastest[1]} 天)")
        print(f"读得最慢: {slowest[0]['title']} ({slowest[1]} 天)")
    else:
        print("读得最快: 暂无")
        print("读得最慢: 暂无")

    conn.close()


def search_books(args):
    conn = get_db()
    cursor = conn.cursor()

    if args.isbn:
        cursor.execute('''
            SELECT * FROM books 
            WHERE isbn = ?
            ORDER BY created_at DESC
        ''', (args.keyword,))
    else:
        keyword = f"%{args.keyword}%"
        cursor.execute('''
            SELECT * FROM books 
            WHERE title LIKE ? OR author LIKE ?
            ORDER BY created_at DESC
        ''', (keyword, keyword))

    books = cursor.fetchall()

    if not books:
        print("No books found")
        conn.close()
        return

    for book in books:
        status_display = {
            'want': '[想读]',
            'reading': '[在读]',
            'done': '[已读]'
        }.get(book['status'], book['status'])
        rating_str = f" ★{book['rating']}" if book['rating'] else ''
        print(f"[{book['id']}] {status_display} {book['title']} - {book['author']}{rating_str}")

    conn.close()


def escape_md_field(value):
    return str(value).replace('|', '\\|')


def export_books(args):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM books ORDER BY created_at DESC')
    books = cursor.fetchall()

    if not books:
        print("No books to export")
        conn.close()
        return

    lines = []
    lines.append("# 书单\n")
    lines.append("| ID | 书名 | 作者 | 状态 | 评分 | 开始日期 | 完成日期 | ISBN |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")

    for book in books:
        status_map = {'want': '想读', 'reading': '在读', 'done': '已读'}
        status = status_map.get(book['status'], book['status'])
        rating = book['rating'] if book['rating'] else '-'
        started_date = book['started_date'][:10] if book['started_date'] else '-'
        finished_date = book['finished_date'][:10] if book['finished_date'] else '-'
        isbn = book['isbn'] if book['isbn'] else '-'
        lines.append(f"| {escape_md_field(book['id'])} | {escape_md_field(book['title'])} | {escape_md_field(book['author'])} | {escape_md_field(status)} | {escape_md_field(rating)} | {escape_md_field(started_date)} | {escape_md_field(finished_date)} | {escape_md_field(isbn)} |")

    for book in books:
        cursor.execute('SELECT * FROM reviews WHERE book_id = ? ORDER BY created_at', (book['id'],))
        reviews = cursor.fetchall()
        if reviews:
            lines.append(f"\n## {escape_md_field(book['title'])} 评论:")
            for review in reviews:
                lines.append(f"- {review['created_at'][:10]}: {escape_md_field(review['content'])}")

    content = "\n".join(lines) + "\n"

    output_file = args.output or 'books.md'
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"Exported {len(books)} books to {output_file}")
    conn.close()


def main():
    init_db()
    migrate_db()
    parser = argparse.ArgumentParser(description='命令行书单管理工具')
    subparsers = parser.add_subparsers(dest='command', help='命令')

    add_parser = subparsers.add_parser('add', help='添加书籍')
    add_parser.add_argument('title', help='书名')
    add_parser.add_argument('author', help='作者')
    add_parser.add_argument('--status', default='want', help='阅读状态 (want/reading/done)')
    add_parser.add_argument('--isbn', help='ISBN号')
    add_parser.add_argument('--rating', type=int, help='评分 (1-5), 仅当status为done时可用')

    status_parser = subparsers.add_parser('status', help='更新阅读状态')
    status_parser.add_argument('book_id', type=int, help='书籍ID')
    status_parser.add_argument('new_status', help='新状态 (want/reading/done)')
    status_parser.add_argument('--rating', type=int, help='评分 (1-5), 仅当status为done时可用')

    review_parser = subparsers.add_parser('review', help='添加书评')
    review_parser.add_argument('book_id', type=int, help='书籍ID')
    review_parser.add_argument('content', help='评论内容')

    list_parser = subparsers.add_parser('list', help='列出书单')
    list_parser.add_argument('--status', help='按状态过滤')
    list_parser.add_argument('--sort-by', default='created', help='排序方式: rating, end_date, created')
    list_parser.add_argument('--with-reviews', action='store_true', help='同时显示评论')

    stats_parser = subparsers.add_parser('stats', help='显示统计')

    search_parser = subparsers.add_parser('search', help='搜索书籍')
    search_parser.add_argument('keyword', help='搜索关键词')
    search_parser.add_argument('--isbn', action='store_true', help='按ISBN精确查找')

    export_parser = subparsers.add_parser('export', help='导出为Markdown')
    export_parser.add_argument('--output', help='输出文件')

    args = parser.parse_args()

    if args.command == 'add':
        add_book(args)
    elif args.command == 'status':
        update_status(args)
    elif args.command == 'review':
        add_review(args)
    elif args.command == 'list':
        list_books(args)
    elif args.command == 'stats':
        show_stats(args)
    elif args.command == 'search':
        search_books(args)
    elif args.command == 'export':
        export_books(args)
    else:
        parser.print_help()


if __name__ == '__main__':
    main()
