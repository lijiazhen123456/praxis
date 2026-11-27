import { useEffect, useState, type ReactNode } from "react";
import { isAxiosError, type AxiosInstance } from "axios";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { describeError } from "@/services/workbench";
import ReadingNote from "@/components/ReadingNote";

export default function LearningPdfReader({ api, url, filename, children }: {
  api: AxiosInstance;
  url: string;
  filename: string;
  children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  return <div className="learning-pdf-reader">
    <div className="learning-pdf-actions"><Button variant="outline" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? "收起 PDF 原件" : "阅读 PDF 原件"}
    </Button><ReadingNote filename={filename} /></div>
    {open && <PdfPreview api={api} url={url} filename={filename} />}
    {children}
  </div>;
}

function PdfPreview({ api, url, filename }: { api: AxiosInstance; url: string; filename: string }) {
  const [objectUrl, setObjectUrl] = useState("");
  const pdf = useQuery({
    queryKey: ["learning-pdf-original", url],
    gcTime: 0,
    staleTime: Infinity,
    retry: false,
    queryFn: async ({ signal }) => {
      let data: Blob;
      try {
        ({ data } = await api.get<Blob>(url, { responseType: "blob", signal, timeout: 0 }));
      } catch (error) {
        if (!isAxiosError(error) || signal.aborted) throw error;
        const status = error.response?.status;
        const body = error.response?.data;
        if (body instanceof Blob && body.size < 65536) {
          const detail = await body.text().then(value => JSON.parse(value)).catch(() => null);
          if (detail?.error?.message) throw new Error([detail.error.message, detail.request_id && `请求编号：${detail.request_id}`].filter(Boolean).join(" · "));
        }
        throw new Error(status ? `PDF 原件读取失败（HTTP ${status}）。` : "PDF 传输中断，请重新读取或先查看提取文字。");
      }
      if (!(await data.slice(0, 1024).text()).includes("%PDF-")) {
        throw new Error("原件无法识别为 PDF。");
      }
      return data.slice(0, data.size, "application/pdf");
    },
  });
  useEffect(() => {
    if (!pdf.data) return;
    const link = URL.createObjectURL(pdf.data);
    setObjectUrl(link);
    return () => URL.revokeObjectURL(link);
  }, [pdf.data]);

  return <div>
      {pdf.isPending && <p role="status">正在读取 PDF 原件。大文件可能需要一些时间。</p>}
      {pdf.isError && <div className="learning-pdf-actions">
        <p role="alert">{pdf.error instanceof Error && !isAxiosError(pdf.error) ? pdf.error.message : describeError(pdf.error)}</p>
        <Button variant="outline" onClick={() => void pdf.refetch()}>重新读取</Button>
      </div>}
      {objectUrl && <>
        <a href={objectUrl} target="_blank" rel="noopener noreferrer">在新标签页打开</a>
        <p className="mission-muted">用阅读器工具栏输入页码、搜索全文或缩放。扫描件能否搜索取决于 PDF 是否含文字层。</p>
        <iframe className="learning-pdf-frame" src={objectUrl} title={`PDF 阅读器：${filename}`} />
      </>}
  </div>;
}
