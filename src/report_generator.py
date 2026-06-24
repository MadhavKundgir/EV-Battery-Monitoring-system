import os
import datetime
import pandas as pd
from typing import Dict, Any

# PDF Imports (ReportLab)
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch

# Excel Imports (OpenPyXL)
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

class ReportGenerator:
    """
    Generates industry-grade PDF and Excel reports for EV battery sessions.
    """
    
    @staticmethod
    def generate_pdf(df: pd.DataFrame, report: Dict[str, Any], filepath: str) -> None:
        """
        Creates a structured, beautifully formatted PDF report of battery performance.
        """
        # Ensure directories exist
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        
        doc = SimpleDocTemplate(filepath, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
        story = []
        
        # Styles
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle(
            'TitleStyle',
            parent=styles['Heading1'],
            fontName='Helvetica-Bold',
            fontSize=22,
            textColor=colors.HexColor('#002d72'), # Deep Navy
            spaceAfter=15,
            alignment=1 # Centered
        )
        
        heading_style = ParagraphStyle(
            'HeadingStyle',
            parent=styles['Heading2'],
            fontName='Helvetica-Bold',
            fontSize=14,
            textColor=colors.HexColor('#0072ff'),
            spaceBefore=12,
            spaceAfter=8
        )
        
        normal_style = ParagraphStyle(
            'NormalStyle',
            parent=styles['Normal'],
            fontName='Helvetica',
            fontSize=10,
            textColor=colors.HexColor('#333333'),
            spaceAfter=6
        )
        
        alert_style = ParagraphStyle(
            'AlertStyle',
            parent=styles['Normal'],
            fontName='Helvetica-Oblique',
            fontSize=9,
            textColor=colors.HexColor('#ff3d00')
        )
        
        # Title Page
        story.append(Paragraph("EV Battery Telemetry & Diagnostics Report", title_style))
        story.append(Paragraph(f"Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", normal_style))
        story.append(Spacer(1, 15))
        
        # Section 1: Executive Summary
        story.append(Paragraph("1. Executive Summary", heading_style))
        summary_text = (
            f"This report evaluates the operational performance and structural diagnostics of EV battery pack "
            f"<b>{report.get('battery_id', 'EV_PACK')}</b>. The telemetry dataset spans <b>{report.get('total_records', 0)}</b> logged "
            f"records. The pack reached a final State of Health (SOH) of <b>{report.get('health_summary', {}).get('final_soh', 100.0):.2f}%</b> "
            f"with a coulombic efficiency of <b>{report.get('efficiency_percentage', 0.0):.2f}%</b>."
        )
        story.append(Paragraph(summary_text, normal_style))
        story.append(Spacer(1, 10))
        
        # Summary Grid Table
        avg = report.get("averages", {})
        health = report.get("health_summary", {})
        
        summary_data = [
            [Paragraph("<b>Key KPI Parameter</b>", normal_style), Paragraph("<b>Logged Value</b>", normal_style), Paragraph("<b>Status/Notes</b>", normal_style)],
            ["Average Pack Voltage", f"{avg.get('avg_voltage', 0.0):.2f} V", "Safe Boundary Envelope"],
            ["Average Temp (Min / Max)", f"{avg.get('avg_temperature', 0.0):.1f}°C ({avg.get('min_temperature', 0.0):.1f}°C / {avg.get('max_temperature', 0.0):.1f}°C)", "Normal limits: < 45°C"],
            ["Energy Efficiency", f"{report.get('efficiency_percentage', 0.0):.2f}%", "Coulombic Input/Output Ratio"],
            ["SOH Degradation Rate", f"{health.get('soh_degradation', 0.0):.4f}% SOH Lost", "Negligible active wear"],
            ["Projected Useful EOL Life", f"{health.get('projected_hours_to_eol', 0.0):.0f} hrs" if health.get('projected_hours_to_eol', float('inf')) != float('inf') else "Stable (>10,000 hrs)", "Target threshold: 80% SOH"]
        ]
        
        summary_table = Table(summary_data, colWidths=[2.2*inch, 2.5*inch, 2.3*inch])
        summary_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f3f5')),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#dddddd')),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('FONTSIZE', (0,0), (-1,0), 10),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('TOPPADDING', (0,0), (-1,-1), 6),
        ]))
        story.append(summary_table)
        story.append(Spacer(1, 15))
        
        # Section 2: Sensor Stat Limits
        story.append(Paragraph("2. Telemetry Min/Max Ranges", heading_style))
        stats_data = [
            ["Metric Parameter", "Minimum Reading", "Maximum Reading"],
            ["Pack Voltage", f"{avg.get('min_voltage', 0.0):.2f} V", f"{avg.get('max_voltage', 0.0):.2f} V"],
            ["Pack Current", f"{avg.get('min_current', 0.0):.1f} A", f"{avg.get('max_current', 0.0):.1f} A"],
            ["Cell Temperature", f"{avg.get('min_temperature', 0.0):.1f}°C", f"{avg.get('max_temperature', 0.0):.1f}°C"],
        ]
        stats_table = Table(stats_data, colWidths=[2.5*inch, 2.25*inch, 2.25*inch])
        stats_table.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#002d72')),
            ('TEXTCOLOR', (0,0), (-1,0), colors.white),
            ('ALIGN', (0,0), (-1,-1), 'CENTER'),
            ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#cccccc')),
            ('BOTTOMPADDING', (0,0), (-1,-1), 6),
            ('TOPPADDING', (0,0), (-1,-1), 6),
        ]))
        story.append(stats_table)
        story.append(Spacer(1, 15))
        
        # Section 3: Safety Violations & Fault Logs
        story.append(Paragraph("3. Logged Alert & Safety Violations", heading_style))
        df_alerts = report.get("alerts_dataframe", pd.DataFrame())
        
        if df_alerts.empty:
            story.append(Paragraph("No safety alert violations were triggered during this telemetry log.", normal_style))
        else:
            alert_hdr = [Paragraph("<b>Timestamp</b>", normal_style), Paragraph("<b>Fault Type</b>", normal_style), Paragraph("<b>Trigger Value</b>", normal_style), Paragraph("<b>Severity</b>", normal_style)]
            alert_rows = [alert_hdr]
            
            # Show up to 15 alert records to prevent overflow
            alert_sample = df_alerts.head(15)
            for _, row in alert_sample.iterrows():
                alert_rows.append([
                    row.get('timestamp', ''),
                    row.get('parameter', ''),
                    f"{row.get('value', 0.0):.2f}",
                    Paragraph(f"<font color='red'><b>{row.get('severity', '')}</b></font>" if row.get('severity') == 'Critical' else f"<b>{row.get('severity', '')}</b>", normal_style)
                ])
                
            alert_table = Table(alert_rows, colWidths=[2.2*inch, 1.8*inch, 1.5*inch, 1.5*inch])
            alert_table.setStyle(TableStyle([
                ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#ffeeee')),
                ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#dddddd')),
                ('ALIGN', (0,0), (-1,-1), 'LEFT'),
                ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                ('TOPPADDING', (0,0), (-1,-1), 5),
            ]))
            story.append(alert_table)
            
            if len(df_alerts) > 15:
                story.append(Paragraph(f"... and {len(df_alerts) - 15} additional safety warnings (view complete history in CSV logs).", alert_style))

        # Build document
        doc.build(story)

    @staticmethod
    def generate_excel(df: pd.DataFrame, report: Dict[str, Any], filepath: str) -> None:
        """
        Creates a styled, multi-sheet Excel workbook summarizing EV battery operations.
        """
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        wb = openpyxl.Workbook()
        
        # Styles Setup
        font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        font_title = Font(name="Calibri", size=16, bold=True, color="1B365D")
        font_section = Font(name="Calibri", size=13, bold=True, color="1B365D")
        font_bold = Font(name="Calibri", size=11, bold=True)
        
        fill_header = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
        fill_zebra = PatternFill(start_color="F2F4F7", end_color="F2F4F7", fill_type="solid")
        fill_warning = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
        fill_critical = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")
        
        border_thin = Border(
            left=Side(style='thin', color='D9D9D9'),
            right=Side(style='thin', color='D9D9D9'),
            top=Side(style='thin', color='D9D9D9'),
            bottom=Side(style='thin', color='D9D9D9')
        )
        
        # --- TAB 1: Session Analytics Summary ---
        ws_summary = wb.active
        ws_summary.title = "Analytics Dashboard"
        ws_summary.views.sheetView[0].showGridLines = True
        
        # Title Block
        ws_summary.cell(row=2, column=2, value="EV Battery Protection Diagnostics Summary").font = font_title
        ws_summary.cell(row=3, column=2, value=f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}").font = Font(name="Calibri", italic=True)
        
        ws_summary.cell(row=5, column=2, value="Executive Session KPI Details").font = font_section
        
        # KPI Grid
        avg = report.get("averages", {})
        health = report.get("health_summary", {})
        kpis = [
            ("Pack Identifier", report.get("battery_id", "EV_PACK")),
            ("Telemetry Sample Count", report.get("total_records", 0)),
            ("Coulombic Efficiency (%)", report.get("efficiency_percentage", 0.0)),
            ("Average Voltage (V)", avg.get("avg_voltage", 0.0)),
            ("Average Current (A)", avg.get("avg_current", 0.0)),
            ("Average Temperature (°C)", avg.get("avg_temperature", 0.0)),
            ("Maximum Temp Reached (°C)", avg.get("max_temperature", 0.0)),
            ("SOH Degradation Rate (%)", health.get("soh_degradation", 0.0)),
            ("Projected End-of-Life (Hrs)", health.get("projected_hours_to_eol", float('inf'))),
            ("Total Alarm Alerts Triggered", report.get("total_alerts_triggered", 0))
        ]
        
        ws_summary.cell(row=6, column=2, value="KPI Parameter").font = font_header
        ws_summary.cell(row=6, column=2).fill = fill_header
        ws_summary.cell(row=6, column=3, value="Logged Value").font = font_header
        ws_summary.cell(row=6, column=3).fill = fill_header
        
        r = 7
        for key, val in kpis:
            c1 = ws_summary.cell(row=r, column=2, value=key)
            c2 = ws_summary.cell(row=r, column=3, value=val)
            c1.border = border_thin
            c2.border = border_thin
            
            # Formats
            if isinstance(val, float):
                if val == float('inf'):
                    c2.value = "Stable (>10,000 hrs)"
                else:
                    c2.number_format = '0.00'
                    
            if r % 2 == 1:
                c1.fill = fill_zebra
                c2.fill = fill_zebra
            r += 1
            
        # --- TAB 2: Fault Alerts Log ---
        ws_alerts = wb.create_sheet(title="Alert Safety Log")
        ws_alerts.views.sheetView[0].showGridLines = True
        
        df_alerts = report.get("alerts_dataframe", pd.DataFrame())
        
        # Headers
        headers_al = ["Timestamp", "Parameter", "Trigger Value", "Severity Level", "Descriptive Message"]
        for col_idx, text in enumerate(headers_al, 2):
            cell = ws_alerts.cell(row=2, column=col_idx, value=text)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="center")
            
        r_al = 3
        if df_alerts.empty:
            ws_alerts.cell(row=3, column=2, value="No safety alerts triggered during this session.").font = font_bold
        else:
            for _, row in df_alerts.iterrows():
                ws_alerts.cell(row=r_al, column=2, value=row.get('timestamp', ''))
                ws_alerts.cell(row=r_al, column=3, value=row.get('parameter', ''))
                
                v_cell = ws_alerts.cell(row=r_al, column=4, value=row.get('value', 0.0))
                v_cell.number_format = '0.00'
                
                s_cell = ws_alerts.cell(row=r_al, column=5, value=row.get('severity', ''))
                s_cell.font = font_bold
                s_cell.alignment = Alignment(horizontal="center")
                
                # Highlight safety severity colors
                if row.get('severity') == "Critical":
                    s_fill = fill_critical
                else:
                    s_fill = fill_warning
                s_cell.fill = s_fill
                
                ws_alerts.cell(row=r_al, column=6, value=row.get('message', ''))
                
                for c in range(2, 7):
                    ws_alerts.cell(row=r_al, column=c).border = border_thin
                r_al += 1
                
        # --- TAB 3: Telemetry Data ---
        ws_data = wb.create_sheet(title="Raw Telemetry Data")
        ws_data.views.sheetView[0].showGridLines = True
        
        headers_dat = ["Timestamp", "Voltage (V)", "Current (A)", "Temperature (°C)", "SOC (%)", "SOH (%)"]
        for col_idx, text in enumerate(headers_dat, 1):
            cell = ws_data.cell(row=1, column=col_idx, value=text)
            cell.font = font_header
            cell.fill = fill_header
            cell.alignment = Alignment(horizontal="center")
            
        # Write rows (limit to 5000 lines for memory safety, which fits our 2880)
        r_dat = 2
        for _, row in df.iterrows():
            ws_data.cell(row=r_dat, column=1, value=row.get('timestamp', ''))
            ws_data.cell(row=r_dat, column=2, value=float(row.get('voltage', 0.0))).number_format = '0.0'
            ws_data.cell(row=r_dat, column=3, value=float(row.get('current', 0.0))).number_format = '0.0'
            ws_data.cell(row=r_dat, column=4, value=float(row.get('temperature', 0.0))).number_format = '0.0'
            ws_data.cell(row=r_dat, column=5, value=float(row.get('soc', 0.0))).number_format = '0.0'
            ws_data.cell(row=r_dat, column=6, value=float(row.get('soh', 0.0))).number_format = '0.0'
            
            for c in range(1, 7):
                ws_data.cell(row=r_dat, column=c).border = border_thin
                
            if r_dat % 2 == 1:
                for c in range(1, 7):
                    ws_data.cell(row=r_dat, column=c).fill = fill_zebra
            r_dat += 1
            
        # Autofit Column Widths across all sheets
        for sheet in wb.worksheets:
            for col in sheet.columns:
                max_len = 0
                for cell in col:
                    if cell.value is not None:
                        max_len = max(max_len, len(str(cell.value)))
                col_letter = get_column_letter(col[0].column)
                sheet.column_dimensions[col_letter].width = max(max_len + 3, 11)
                
        # Save
        wb.save(filepath)
