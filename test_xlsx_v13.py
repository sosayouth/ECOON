import io, unittest
from openpyxl import Workbook
from server import FIELDS
from xlsx_batch_v13 import stage

def wb(rows):
    book=Workbook();sheet=book.active;sheet.append(FIELDS)
    for row in rows:sheet.append([row.get(k) for k in FIELDS])
    b=io.BytesIO();book.save(b);book.close();return b.getvalue()

class ExcelStage(unittest.TestCase):
    def test_null_and_zero(self):
        row={'year':2027,'month':1,'electric_amount':0,'gas_amount':123,'visits':3}
        data=stage('example.xlsx',wb([row]))
        self.assertEqual(data[0]['payload']['utility']['electric']['amount'],0)
        self.assertIsNone(data[0]['payload']['utility']['water']['amount'])
        self.assertIsNone(data[0]['expected_revision'])
    def test_invalid(self):
        row={'year':2027,'month':2,'electric_amount':100}
        for rows in [[row,row],[{**row,'actual_days':29}],[{**row,'gas_quantity':5}],[{**row,'electric_amount':'=1+2'}],[{**row,'youth':5,'visits':3}],[{**row,'electric_amount':-1}]]:
            with self.subTest(rows=rows),self.assertRaises(ValueError):stage('example.xlsx',wb(rows))
    def test_csv(self):
        row={'year':2027,'month':1,'gas_amount':0}
        data=(','.join(FIELDS)+'\n'+','.join(str(row.get(k,'')) for k in FIELDS)).encode()
        self.assertEqual(stage('example.csv',data)[0]['payload']['utility']['gas']['amount'],0)

if __name__=='__main__':unittest.main()
