import { useEffect, useRef, useState } from "react";
import { isAxiosError } from "axios";
import {
  Alert,
  Button,
  ConfigProvider,
  Input,
  Select,
  Form,
  Modal,
  Popconfirm,
  Typography,
} from "antd";
import { Outlet } from "umi";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import {
  getMe,
  getWorkspaceContext,
  identityAction,
} from "@/services/identity";
import type { MeResponse } from "@/services/identity";
import { SessionContext } from "@/contexts/session";
import "./workspace.css";
import "@/styles/growth.css";
import "@/styles/loop.css";
import GrowthFrame from "@/components/GrowthFrame";
import SystemChat from "@/components/SystemChat";
import { ReadingNoteProvider } from "@/components/ReadingNote";
import AuthEntry from "@/components/AuthEntry";
import { MissionProvider } from "@/contexts/missions";
import { GrowthProvider } from "@/contexts/growth";

const workspaceTheme = { token: { colorPrimary: "#4b46b5", borderRadius: 10 } };
const tabSessionKey = "praxis.tab-session";
type TabSession = { token: string; workspaceId: string };

function readTabSession(): TabSession | undefined {
  try {
    const value = JSON.parse(window.sessionStorage.getItem(tabSessionKey) || "null");
    if (typeof value?.token === "string" && value.token && typeof value?.workspaceId === "string") {
      return value;
    }
  } catch { /* Session storage can be disabled by the browser. */ }
}

function writeTabSession(value?: TabSession) {
  try {
    if (value) window.sessionStorage.setItem(tabSessionKey, JSON.stringify(value));
    else window.sessionStorage.removeItem(tabSessionKey);
  } catch { /* The in-memory session still works. */ }
}

export default function AppLayout() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: { retry: 1, staleTime: 30000 },
          mutations: { retry: false },
        },
      }),
  );

  const [token, setToken] = useState("");
  const [entryMode, setEntryMode] = useState<"login" | "register">(
    "login",
  );
  const [me, setMe] = useState<MeResponse | null>(null);
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const [loading, setLoading] = useState(() => !!readTabSession());
  const [error, setError] = useState<string | null>(null);
  const [management, setManagement] = useState(false);
  const [invitation, setInvitation] = useState("");
  const [pendingInvites, setPendingInvites] = useState<
    { id: string; email: string; role?: string }[]
  >([]);
  const [members, setMembers] = useState<
    { id: string; email: string; role: string }[]
  >([]);
  const credential = useRef("");
  const restorationStarted = useRef(false);
  const owner =
    me?.workspaces.find((space) => space.id === workspaceId)?.role === "owner";
  const memberRoles = [
    { value: "member", label: "编辑成员" },
    { value: "viewer", label: "只读成员" },
  ];

  async function manage(path: string, data?: object, method = "POST") {
    setLoading(true);
    setError(null);
    try {
      const result = await identityAction<{ token?: string; id?: string }>(
        path,
        data,
        token,
        method,
      );
      if (result?.token) setInvitation(result.token);
      const current = await getMe(token);
      setMe(current);
      setWorkspaceName(
        current.workspaces.find((space) => space.id === workspaceId)?.name ??
          "",
      );
      return true;
    } catch {
      setError("空间操作失败，请检查权限、邀请状态或输入。");
      return false;
    } finally {
      setLoading(false);
    }
  }

  function remember(accessToken: string, activeWorkspaceId: string) {
    credential.current = accessToken;
    setToken(accessToken);
    writeTabSession({ token: accessToken, workspaceId: activeWorkspaceId });
  }

  function clearSession(message?: string) {
    credential.current = "";
    writeTabSession();
    queryClient.clear();
    setMe(null);
    setWorkspaceName("");
    setWorkspaceId("");
    setToken("");
    setManagement(false);
    setError(message || null);
  }

  function requireLogin(deniedToken: string) {
    if (credential.current === deniedToken) {
      clearSession("当前登录已失效，请重新进入。");
    }
  }

  async function connect(accessToken = token.trim(), preferredWorkspace?: string) {
    setLoading(true);
    setError(null);

    try {
      const currentUser = await getMe(accessToken);
      const workspace = currentUser.workspaces.find(item => item.id === preferredWorkspace) ?? currentUser.workspaces[0];

      if (!workspace) {
        setError("当前用户没有可访问空间，请先完成 D05 初始化。");
        return;
      }

      const context = await getWorkspaceContext(accessToken, workspace.id);

      setMe(currentUser);
      remember(accessToken, context.id);
      setWorkspaceName(context.name);
      setWorkspaceId(context.id);
    } catch (error) {
      if (preferredWorkspace && isAxiosError(error) && error.response?.status === 401) {
        clearSession("当前登录已失效，请重新进入。");
      } else setError("连接失败，请检查访问凭据、后端状态和空间成员关系。");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (restorationStarted.current) return;
    restorationStarted.current = true;
    const saved = readTabSession();
    if (saved) void connect(saved.token, saved.workspaceId);
  }, []);

  async function disconnect() {
    if (token.startsWith("pxs_")) {
      try {
        await identityAction("/auth/logout", undefined, token);
      } catch (error) {
        if (!isAxiosError(error) || error.response?.status !== 401) {
          setError("未能撤销会话，请重试。");
          return;
        }
      }
    }
    clearSession();
  }

  async function account(values: {
    email: string;
    password: string;
    display_name?: string;
  }) {
    setLoading(true);
    setError(null);
    try {
      const result = await identityAction<{ token: string }>(
        entryMode === "register" ? "/auth/register" : "/auth/login",
        values,
      );
      await connect(result.token);
    } catch {
      setError(
        entryMode === "register"
          ? "注册失败，请检查邮箱、昵称和密码。"
          : "登录失败，请检查邮箱和密码。",
      );
    } finally {
      setLoading(false);
    }
  }

  if (!me) {
    return (
      <AuthEntry
        key={entryMode}
        mode={entryMode}
        onMode={(mode) => {
          setError(null);
          setEntryMode(mode);
        }}
        loading={loading}
        error={error}
        onAccount={account}
      />
    );
  }

  return (
    <ConfigProvider theme={workspaceTheme}>
      <SessionContext.Provider
        value={{
          token: token.trim(),
          userId: me.id,
          workspaceId,
          workspaces: me.workspaces,
          refreshIdentity: async () => setMe(await getMe(token.trim())),
          onUnauthorized: requireLogin,
        }}
      >
        <QueryClientProvider client={queryClient}>
          <GrowthProvider key={`${me.id}:${workspaceId}`}>
            <MissionProvider>
              <GrowthFrame
                displayName={me.display_name}
                workspaceName={workspaceName}
                workspacePicker={
                  <Select
                    className="praxis-space-select"
                    aria-label="切换空间"
                    value={workspaceId}
                    options={me.workspaces.map((space) => ({
                      value: space.id,
                      label: space.name,
                    }))}
                    onChange={(id) => {
                      queryClient.clear();
                      remember(token, id);
                      setWorkspaceId(id);
                      setWorkspaceName(
                        me.workspaces.find((space) => space.id === id)?.name ??
                          "",
                      );
                    }}
                  />
                }
                actions={
                  <>
                    {/* Existing account actions */}{" "}
                    <Button
                      onClick={() => {
                        setMembers([]);
                        setPendingInvites([]);
                        setInvitation("");
                        setManagement(true);
                      }}
                    >
                      管理空间
                    </Button>
                    {token.startsWith("pxs_") && (
                      <Button
                        onClick={async () => {
                          try {
                            remember(
                              (
                                await identityAction<{ token: string }>(
                                  "/auth/rotate",
                                  undefined,
                                  token,
                                )
                              ).token,
                              workspaceId,
                            );
                          } catch {
                            setError("令牌轮换失败，请重新登录。");
                          }
                        }}
                      >
                        轮换令牌
                      </Button>
                    )}
                    <Button onClick={disconnect}>断开连接</Button>
                  </>
                }
              >
                {error && <Alert type="error" message={error} />}
                <SystemChat key={`${me.id}:${workspaceId}`}>
                  <ReadingNoteProvider><Outlet /></ReadingNoteProvider>
                </SystemChat>
              </GrowthFrame>
              <Modal
                title="空间与邀请"
                open={management}
                footer={null}
                onCancel={() => setManagement(false)}
              >
                {error && <Alert type="error" message={error} />}
                <Form
                  layout="inline"
                  disabled={loading}
                  initialValues={{ kind: "personal" }}
                  onFinish={(values) => manage("/workspaces", values)}
                >
                  <Form.Item name="name" rules={[{ required: true }]}>
                    <Input placeholder="新空间名称" maxLength={100} />
                  </Form.Item>
                  <Form.Item name="kind">
                    <Select
                      options={[
                        { value: "personal", label: "个人" },
                        { value: "team", label: "团队" },
                      ]}
                    />
                  </Form.Item>
                  <Button htmlType="submit">创建</Button>
                </Form>
                <Form
                  layout="inline"
                  disabled={loading}
                  onFinish={(values) => manage("/invitations/respond", values)}
                >
                  <Form.Item name="token" rules={[{ required: true }]}>
                    <Input placeholder="收到的邀请码" />
                  </Form.Item>
                  <Form.Item name="accept" initialValue={true}>
                    <Select
                      options={[
                        { value: true, label: "接受" },
                        { value: false, label: "拒绝" },
                      ]}
                    />
                  </Form.Item>
                  <Button htmlType="submit">处理邀请</Button>
                </Form>
                {owner && (
                  <>
                    <Form
                      layout="inline"
                      disabled={loading}
                      onFinish={(values) =>
                        manage(`/workspaces/${workspaceId}`, values, "PATCH")
                      }
                    >
                      <Form.Item name="name" rules={[{ required: true }]}>
                        <Input placeholder="当前空间新名称" maxLength={100} />
                      </Form.Item>
                      <Button htmlType="submit">重命名</Button>
                    </Form>
                    <Form
                      layout="inline"
                      initialValues={{ role: "member" }}
                      disabled={loading}
                      onFinish={(values) =>
                        manage(`/workspaces/${workspaceId}/invitations`, values)
                      }
                    >
                      <Form.Item
                        name="email"
                        rules={[{ required: true, type: "email" }]}
                      >
                        <Input placeholder="团队成员邮箱" />
                      </Form.Item>
                      <Form.Item name="role" label="邀请角色">
                        <Select options={memberRoles} />
                      </Form.Item>
                      <Button htmlType="submit">生成邀请</Button>
                    </Form>
                    {invitation && (
                      <Typography.Paragraph copyable>
                        {invitation}
                      </Typography.Paragraph>
                    )}
                    <Button
                      onClick={async () => {
                        try {
                          setPendingInvites(
                            await identityAction(
                              `/workspaces/${workspaceId}/invitations`,
                              undefined,
                              token,
                              "GET",
                            ),
                          );
                        } catch {
                          setError("无法读取邀请列表。");
                        }
                      }}
                    >
                      待处理邀请
                    </Button>
                    {pendingInvites.map((item) => (
                      <div key={item.id}>
                        {item.email} · {memberRoles.find((role) => role.value === item.role)?.label ?? "编辑成员"}
                        <Button
                          disabled={loading}
                          onClick={async () => {
                            await manage(
                              `/workspaces/${workspaceId}/invitations/${item.id}`,
                              undefined,
                              "DELETE",
                            );
                            setPendingInvites([]);
                          }}
                        >
                          撤销邀请
                        </Button>
                      </div>
                    ))}
                    <Button
                      onClick={async () => {
                        try {
                          setMembers(
                            await identityAction(
                              `/workspaces/${workspaceId}/members`,
                              undefined,
                              token,
                              "GET",
                            ),
                          );
                        } catch {
                          setError("无法读取成员列表。");
                        }
                      }}
                    >
                      查看成员
                    </Button>
                    {members.map((member) => (
                      <div key={member.id}>
                        {member.email}
                        {member.role === "owner" ? " · 所有者" : <Select
                          aria-label={`${member.email} 的角色`}
                          value={member.role}
                          options={memberRoles}
                          disabled={loading}
                          onChange={async (role) => {
                            if (await manage(`/workspaces/${workspaceId}/members/${member.id}`, { role }, "PATCH")) {
                              setMembers((items) => items.map((item) => item.id === member.id ? { ...item, role } : item));
                            }
                          }}
                        />}
                        {member.role !== "owner" && (
                          <Button
                            disabled={loading}
                            onClick={async () => {
                              await manage(
                                `/workspaces/${workspaceId}/members/${member.id}`,
                                undefined,
                                "DELETE",
                              );
                              setMembers([]);
                            }}
                          >
                            移除
                          </Button>
                        )}
                        {member.role === "member" && (
                          <Popconfirm
                            title="将团队所有权转让给该成员？"
                            onConfirm={() =>
                              manage(
                                `/workspaces/${workspaceId}/members/${member.id}/transfer`,
                              )
                            }
                          >
                            <Button disabled={loading}>转让所有权</Button>
                          </Popconfirm>
                        )}
                      </div>
                    ))}
                  </>
                )}
              </Modal>
            </MissionProvider>
          </GrowthProvider>
        </QueryClientProvider>
      </SessionContext.Provider>
    </ConfigProvider>
  );
}
