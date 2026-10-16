import Link from 'next/link';
export default function NotFound() {
  return (
    <div className="state">
      <h1>404</h1>
      <p>Page unavailable · الصفحة غير موجودة</p>
      <Link className="button" href="/studies">
        Studies / الفحوص
      </Link>
    </div>
  );
}
