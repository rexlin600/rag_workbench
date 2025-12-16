import { CloudServerOutlined } from '@ant-design/icons';
import { Card, Collapse, Popover, Space, Switch, Table, Tag, Typography, message } from 'antd';
import React, { useEffect, useState } from 'react';
import { configAPI } from '../../api';

const { Title } = Typography;
const { Panel } = Collapse;

const VectorDatabaseConfig = () => {
  const [databases, setDatabases] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await configAPI.getVectorDatabases(true); // 包含已禁用的
      const dbs = res.vector_databases || [];
      
      // 转换为数据库数据并排序
      const dbTableData = dbs.map((db) => {
        const indexModes = (db.index_modes || []).map((mode) => ({
          key: `${db.name}-${mode.name}`,
          name: mode.name,
          display_name: mode.display_name,
          description: mode.description,
        }));
        
        // 排序索引模式
        indexModes.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
        
        return {
          key: db.name,
          name: db.name,
          display_name: db.display_name,
          description: db.description,
          index_modes: indexModes,
          index_modes_count: indexModes.length,
          enable: db.enable !== false,
        };
      });
      
      dbTableData.sort((a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'));
      setDatabases(dbTableData);
    } catch (error) {
      console.error('加载数据失败:', error);
      message.error('加载配置失败');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleDatabase = async (dbName, enabled) => {
    try {
      const apiCall = enabled 
        ? configAPI.enableVectorDatabase 
        : configAPI.disableVectorDatabase;
      
      await apiCall({
        db_name: dbName,
      });
      
      // 直接更新本地状态，不重新加载数据
      setDatabases(prevDatabases => 
        prevDatabases.map(db => 
          db.name === dbName 
            ? { ...db, enable: enabled }
            : db
        )
      );
      
      message.success(`${enabled ? '启用' : '禁用'}成功`);
    } catch (error) {
      message.error(`${enabled ? '启用' : '禁用'}失败: ${error.message}`);
    }
  };

  const modeColumns = [
    {
      title: '索引模式名称',
      dataIndex: 'display_name',
      key: 'display_name',
      width: 200,
      sorter: (a, b) => a.display_name.localeCompare(b.display_name, 'zh-CN'),
      render: (text, record) => (
        <Space>
          <Tag color="green">{text}</Tag>
          <span style={{ color: '#999', fontSize: 12 }}>
            ({record.name})
          </span>
        </Space>
      ),
    },
    {
      title: '描述',
      dataIndex: 'description',
      key: 'description',
    },
  ];

  return (
    <div>
      <Title level={2}>
        <CloudServerOutlined /> 向量数据库配置
      </Title>
      
      <Card loading={loading}>
        <Collapse
          defaultActiveKey={[]}
          expandIconPosition="start"
        >
          {databases.map((db) => (
            <Panel
              key={db.key}
              header={
                <Space>
                  <Tag color="blue" style={{ fontSize: 14, margin: 0 }}>
                    {db.display_name}
                  </Tag>
                  <span style={{ color: '#999', fontSize: 12 }}>
                    ({db.name})
                  </span>
                  <Popover
                    title="索引模式列表"
                    content={
                      <div>
                        {db.index_modes.map((mode, idx) => (
                          <Tag key={idx} style={{ marginBottom: 4 }}>
                            {mode.display_name}
                          </Tag>
                        ))}
                      </div>
                    }
                  >
                    <Tag color="purple">{db.index_modes_count} 个模式</Tag>
                  </Popover>
                  <Tag color={db.enable ? 'success' : 'default'}>
                    {db.enable ? '已启用' : '已禁用'}
                  </Tag>
                  <span
                    onMouseDown={(e) => {
                      e.stopPropagation();
                    }}
                    onClick={(e) => {
                      e.stopPropagation();
                    }}
                  >
                    <Switch
                      checked={db.enable}
                      onChange={(checked) => handleToggleDatabase(db.name, checked)}
                      checkedChildren="启用"
                      unCheckedChildren="禁用"
                    />
                  </span>
                </Space>
              }
            >
              <Table
                columns={modeColumns}
                dataSource={db.index_modes}
                pagination={false}
                size="small"
                rowKey="key"
              />
            </Panel>
          ))}
        </Collapse>
      </Card>
    </div>
  );
};

export default VectorDatabaseConfig;
