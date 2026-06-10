// 扫码登录弹窗
// 显示二维码图片和说明文字，支持点击"已完成扫码"关闭

import { useEffect, useState } from 'react';

interface QRLoginModalProps {
  isOpen: boolean;
  onClose: () => void;
  exporterBaseUrl: string;
}

export function QRLoginModal({ isOpen, onClose, exporterBaseUrl }: QRLoginModalProps) {
  const [qrUrl, setQrUrl] = useState<string>('');

  useEffect(() => {
    if (isOpen && exporterBaseUrl) {
      // 通过 Google Chart API 生成二维码
      const accountUrl = `${exporterBaseUrl}/dashboard/account`;
      const encoded = encodeURIComponent(accountUrl);
      setQrUrl(
        `https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=${encoded}`
      );
    }
  }, [isOpen, exporterBaseUrl]);

  if (!isOpen) return null;

  const accountUrl = `${exporterBaseUrl}/dashboard/account`;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      {/* 遮罩 */}
      <div
        className="absolute inset-0 bg-black/40"
        onClick={onClose}
      />

      {/* 弹窗 */}
      <div className="relative bg-surface rounded-lg border border-border shadow-xl p-6 w-full max-w-sm mx-4">
        <div className="text-center">
          <h3 className="font-heading font-semibold text-text text-lg mb-1">
            微信公众号扫码登录
          </h3>
          <p className="text-sm text-text-muted mb-4">
            使用微信扫描下方二维码完成登录
          </p>

          {/* 二维码 */}
          <div className="bg-white rounded-lg p-3 inline-block mb-4 border border-border">
            {qrUrl ? (
              <img
                src={qrUrl}
                alt="微信公众号扫码登录二维码"
                className="w-48 h-48"
              />
            ) : (
              <div className="w-48 h-48 bg-border rounded animate-pulse flex items-center justify-center">
                <span className="text-xs text-text-muted">加载中...</span>
              </div>
            )}
          </div>

          <p className="text-xs text-text-muted mb-1">
            或点击下方链接在浏览器中打开：
          </p>
          <a
            href={accountUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-primary hover:underline break-all"
          >
            {accountUrl}
          </a>

          <div className="mt-5">
            <button
              onClick={onClose}
              className="w-full px-4 py-2.5 bg-primary text-white rounded-md text-sm font-medium hover:bg-primary-dark transition-fast"
            >
              已完成扫码，关闭
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
