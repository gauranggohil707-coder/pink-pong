import { Router } from 'express';
import { getAnalyticsBundle } from '../db/database.js';
import { generateAgeingExcelBuffer } from '../reports/excelReport.js';
import { generateAgeingPdfBuffer } from '../reports/pdfReport.js';

const router = Router();

router.get('/ageing/excel', async (req, res) => {
  try {
    const userId = req.user!.uid;
    const bundle = getAnalyticsBundle(userId);
    const openInvoices = bundle.invoices.filter((i) => i.isOpen);

    const buffer = await generateAgeingExcelBuffer({
      ageing: bundle.ageing,
      openInvoices,
      datasetName: bundle.meta.fileName,
    });

    const today = new Date().toISOString().slice(0, 10);
    res.setHeader(
      'Content-Type',
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    );
    res.setHeader(
      'Content-Disposition',
      `attachment; filename="LedgerPulse_Ageing_Report_${today}.xlsx"`
    );
    res.send(buffer);
  } catch (err) {
    console.error('GET /api/reports/ageing/excel error:', err);
    res.status(500).json({
      error: err instanceof Error ? err.message : 'Failed to generate Excel ageing report.',
    });
  }
});

router.get('/ageing/pdf', async (req, res) => {
  try {
    const userId = req.user!.uid;
    const bundle = getAnalyticsBundle(userId);
    const openInvoices = bundle.invoices.filter((i) => i.isOpen);

    const buffer = await generateAgeingPdfBuffer({
      ageing: bundle.ageing,
      openInvoices,
      datasetName: bundle.meta.fileName,
    });

    const today = new Date().toISOString().slice(0, 10);
    res.setHeader('Content-Type', 'application/pdf');
    res.setHeader(
      'Content-Disposition',
      `attachment; filename="LedgerPulse_Ageing_Report_${today}.pdf"`
    );
    res.send(buffer);
  } catch (err) {
    console.error('GET /api/reports/ageing/pdf error:', err);
    res.status(500).json({
      error: err instanceof Error ? err.message : 'Failed to generate PDF ageing report.',
    });
  }
});

export default router;
